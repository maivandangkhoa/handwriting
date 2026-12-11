"""Finding a projected canvas in the camera image, shared by the apps that run on a projector.

Geometry calibration is a small state machine fed by camera frames:
  dark -> markers      the canvas is shown black, then with four bright discs; differencing the frames finds them
  manual               fallback when the discs were not found: the user clicks them on the camera preview
By default the discs sit near the canvas corners; a subclass can move them (`markers`, `marker_radius`) and says what
happens once the canvas is found (`_geometry_found`).
"""
import logging
import os
import time

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF

from . import config
from . import camera_pose
from .calibration import CalibrationError, CoordinateMapper
from .hand_tracker import Box, crop_box
from .stereo_touch import StereoTouch
from .preview import preview_to_view
from .projector_calib import MarkerError, find_markers, order_corners

log = logging.getLogger(__name__)
Point = tuple[float, float]
DISC_FRACTIONS = [(0.08, 0.10), (0.92, 0.10), (0.92, 0.90), (0.08, 0.90)]   # TL, TR, BR, BL of the canvas
DISC_RADIUS = 0.03    # of the canvas width


def _mean(frames: list) -> np.ndarray | None:
    """Pixel-wise mean of float32 frames as uint8 (averaging cuts webcam noise), or None for no frames."""
    return np.clip(np.mean(frames, axis=0) + 0.5, 0, 255).astype(np.uint8) if frames else None


class ProjectorSurface:
    ready_phase = "play"     # the phase in which the app is up and running; a finished calibration survives a camera stop

    def __init__(self, frame_size: tuple[int, int], canvas_size: tuple[int, int], mirror: bool, flip_vertical: bool):
        self.canvas_size = canvas_size
        self.mapper = CoordinateMapper(frame_size, canvas_size, mirror=mirror, flip_vertical=flip_vertical)
        self.peer = CoordinateMapper(frame_size, canvas_size, mirror=False)   # the touch camera "B" (stereo_touch.py)
        self.peer_source = None      # callable -> (seq, frame) | None: camera B's newest frame, set by the UI
        self.stereo = StereoTouch()
        self._peer_dark = None
        self.phase = "idle"
        self.message = "Open the canvas on the projector screen, then press Calibrate Projector."
        self._phase_start = 0.0
        self._dark = None
        self._pending: list[Point] = []
        self._shots: list = []           # camera A frames of the current calibration pattern, averaged
        self._peer_shots: dict = {}      # camera B's, by sequence number

    # ---- what the canvas should show ----
    @property
    def pattern(self) -> str | None:
        return {"dark": "dark", "markers": "markers", "manual": "markers"}.get(self.phase)

    @property
    def markers(self) -> list[Point]:
        w, h = self.canvas_size
        return [(fx * w, fy * h) for fx, fy in DISC_FRACTIONS]

    @property
    def marker_radius(self) -> float:
        return DISC_RADIUS * self.canvas_size[0]

    # Extras the canvas may draw; apps that have them override.
    paints_canvas = False    # True: the app draws the whole canvas itself via `paint`
    target = None            # canvas point of a ring to touch while recording references
    progress = 0.0           # 0..1 hold progress shown on that ring
    dwell_square = None      # canvas centre of the square a point-and-hold is filling
    hint = ""                # instruction drawn on the projected canvas

    # ---- calibration ----
    def start_calibration(self, now: float | None = None) -> None:
        self.mapper.reset()
        self.peer.reset()
        self.stereo.reset()
        self._pending, self._dark, self._peer_dark = [], None, None
        self.stereo_note = ""
        self._enter("dark", "Calibrating: keep your hands away from the projected canvas.", now)

    def camera_stopped(self) -> None:
        """The camera went away: an unfinished calibration cannot continue (a finished one is kept)."""
        if self.mapper.calibrated and self.phase == self.ready_phase:
            self._camera_lost()
        elif self.phase != "idle":
            self.phase, self.message = "idle", "Calibration interrupted: press Calibrate Projector."

    def _camera_lost(self) -> None:
        pass

    def _enter(self, phase: str, message: str, now: float | None = None) -> None:
        log.info("projector phase %s -> %s: %s", self.phase, phase, message)
        self.phase, self.message = phase, message
        self._phase_start = time.monotonic() if now is None else now

    def click(self, x: float, y: float, label) -> None:
        """Manual fallback: the user clicks the four discs (any order) on the camera preview."""
        point = preview_to_view(x, y, label, self.mapper.frame_size[0]) if self.phase == "manual" else None
        if point is None:
            return
        self._pending.append(point)
        if len(self._pending) < 4:
            self.message = f"Clicked {len(self._pending)}/4 discs. Click the next one."
        else:
            self._set_geometry(self._pending)

    def _set_geometry(self, view_points: list[Point]) -> None:
        try:
            self.mapper.calibrate(order_corners(view_points), self.markers)
        except CalibrationError as exc:
            self._pending = []
            self._enter("manual", f"Calibration rejected ({exc}). Click the 4 discs on the preview.")
            return
        self._orient_stereo()
        self._geometry_found()

    def _geometry_found(self) -> None:
        raise NotImplementedError

    def _geometry_step(self, frame, now: float) -> None:
        """Once the pattern has settled, average PROJECTOR_CALIB_FRAMES frames of each camera, then act on them."""
        if now - self._phase_start < config.PROJECTOR_PHASE_S:
            self._shots, self._peer_shots = [], {}
            return
        self._shots.append(frame.astype(np.float32))
        if (item := self._peer_item()) is not None:
            self._peer_shots.setdefault(item[0], item[1].astype(np.float32))   # by sequence number: each frame once
        if len(self._shots) < config.PROJECTOR_CALIB_FRAMES:
            return
        frame, peer = _mean(self._shots), _mean(list(self._peer_shots.values()))
        self._shots, self._peer_shots = [], {}
        if self.phase == "dark":
            self._dark, self._peer_dark = frame, peer
            self._enter("markers", "Calibrating: finding the four corner discs…", now)
            return
        self._peer_geometry(peer)
        try:
            found = find_markers(self._dark, frame)
        except MarkerError as exc:
            log.warning("projector calibration: %s", exc)
            self._dump_debug(frame)
            self._pending = []
            self._enter("manual", f"{exc} Or click the 4 discs on the camera preview.", now)
            return
        self._set_geometry([self.mapper.to_view(p) for p in found])

    # ---- the second camera (two-camera touch) ----
    def _peer_item(self):
        """(seq, frame) of camera B's newest frame, or None."""
        return self.peer_source() if self.peer_source is not None else None

    def _peer_geometry(self, lit) -> None:
        """Camera B sees the same dark / disc frames as camera A; failing here only leaves touch to camera A."""
        if self._peer_dark is None or lit is None:
            return
        try:
            self.peer.calibrate(order_corners(find_markers(self._peer_dark, lit)), self.markers)
        except (MarkerError, CalibrationError) as exc:
            reason = str(exc) if isinstance(exc, MarkerError) else "the spots it found are not the four canvas corners"
            log.warning("touch camera calibration: %s (%s)", reason, exc)
            self._dump_debug(lit, self._peer_dark, "touch_")
            self.stereo_note = (f"Two-camera touch off: the touch camera did not find the 4 discs: {reason} "
                                "Make sure it sees the whole projected canvas, then calibrate again.")

    def _orient_stereo(self) -> None:
        """Both cameras calibrated: the parallax direction from where they stand, or no stereo if they stand too close."""
        if not self.peer.calibrated:
            return
        a = camera_pose.lean(self.canvas_in_view(), self.mapper.frame_size, self.canvas_size)
        b = camera_pose.lean(self.peer.canvas_to_view_many(self._corners()), self.peer.frame_size, self.canvas_size)
        spread = camera_pose.spread(a, b) if a is not None and b is not None else 0.0
        log.info("touch cameras: lean A %s, lean B %s, spread %.2f", a, b, spread)
        if spread < config.STEREO_MIN_SPREAD:
            self.peer.reset()
            self.stereo_note = (f"Two-camera touch off: the cameras see the wall from too similar angles (spread "
                                f"{spread:.2f} < {config.STEREO_MIN_SPREAD}). Put them on either side of the screen.")
            return
        self.stereo_note = ""
        self.stereo.orient((a[0] - b[0], a[1] - b[1]))

    stereo_note = ""

    def _corners(self) -> list[Point]:
        return [(0, 0), (self.canvas_size[0], 0), self.canvas_size, (0, self.canvas_size[1])]

    @property
    def stereo_ready(self) -> bool:
        return self.mapper.calibrated and self.peer.calibrated

    def feed_touch(self, cam: str, det, now: float) -> None:
        """A detection from camera `cam` ("A" = main, "B" = touch camera) for the two-camera touch."""
        if not self.stereo_ready:
            return
        mapper = self.mapper if cam == "A" else self.peer
        p = None
        if det.tip_px is not None and (c := mapper.map(det.tip_px, clamp=False)) is not None:
            w, h = self.canvas_size
            m = config.STEREO_NEAR * w
            if -m <= c[0] <= w + m and -m <= c[1] <= h + m:
                p = (c[0] / w, c[1] / w)
        self.stereo.update(cam, p, det.taken_at, now)

    def stereo_touching(self, now: float) -> bool | None:
        """Whether the fingertip presses the wall per both cameras; None when they cannot tell (one camera, or one of
        them has not seen the hand lately): the app falls back to its one-camera touch."""
        if not self.stereo_ready or not self.stereo.recent(now):
            return None
        return self.stereo.pressed(now)

    def peer_roi(self) -> Box | None:
        view = self.peer.canvas_to_view_many(self._corners())
        return None if view is None else crop_box(view, self.peer.frame_size)

    def _dump_debug(self, lit, dark=None, prefix: str = "") -> None:
        """With FINGERTRACE_DEBUG_DIR set, keep the two calibration frames of a failed attempt for inspection."""
        folder, dark = os.environ.get("FINGERTRACE_DEBUG_DIR"), self._dark if dark is None else dark
        if folder and dark is not None:
            cv2.imwrite(os.path.join(folder, f"{prefix}calib_dark.png"), dark)
            cv2.imwrite(os.path.join(folder, f"{prefix}calib_lit.png"), lit)
            log.info("%scalibration frames saved to %s", prefix, folder)

    def canvas_in_view(self) -> list[Point] | None:
        """The four canvas corners as seen in the camera view, once calibrated."""
        return self.mapper.canvas_to_view_many(self._corners())

    def hand_roi(self) -> Box | None:
        """Raw-frame region around the calibrated canvas that the hand tracker should look at, or None (whole frame)."""
        view = self.canvas_in_view()
        if view is None:
            return None
        return crop_box([self.mapper.to_view(p) for p in view], self.mapper.frame_size)   # to_view is its own inverse

    # ---- preview overlay ----
    def overlay(self, pixmap: QPixmap) -> None:
        if pixmap.isNull():
            return
        scale = config.PREVIEW_WIDTH / self.mapper.frame_size[0]
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.Antialiasing)
        if self.phase == "manual":
            p.setPen(QPen(QColor(255, 60, 60), 2))
            for x, y in self._pending:
                p.drawEllipse(QPointF(x * scale, y * scale), 5, 5)
        elif self.mapper.calibrated:
            view = self.canvas_in_view()
            if view is not None:
                p.setPen(QPen(QColor(0, 255, 255, 170), 2))
                p.drawPolygon(QPolygonF([QPointF(x * scale, y * scale) for x, y in view]))
            if (roi := self.hand_roi()) is not None:     # the region the hand tracker looks at
                a, b = self.mapper.to_view(roi[:2]), self.mapper.to_view(roi[2:])
                p.setPen(QPen(QColor(255, 255, 255, 120), 1, Qt.DashLine))
                p.drawRect(QRectF(QPointF(a[0] * scale, a[1] * scale), QPointF(b[0] * scale, b[1] * scale)).normalized())
            if (pointer := self.pointer_ring()) is not None:
                v = self.mapper.canvas_to_view(pointer[0])
                if v is not None:
                    p.setPen(QPen(pointer[1], 3))
                    p.drawEllipse(QPointF(v[0] * scale, v[1] * scale), 7, 7)
        p.end()

    def pointer_ring(self) -> tuple[Point, QColor] | None:
        """Canvas point and colour of the marker the preview draws for the pointer, or None."""
        return None
