"""Vivia on the projector: the whole Vivia screen (game menu, the games, info bar) driven by the fingertip.

Geometry calibration (dark -> four corner discs, or manual clicks) is ProjectorSurface's. Unlike the single-game apps
this one also runs uncalibrated, with the camera frame mapped straight onto the screen, as Vivia does before its first
calibration. Pressing is by holding still. With one camera the hold keeps its full time; when both cameras see the
fingertip on the wall the hold takes a third of it (Press.hold_scale). It never presses at once: the two-camera
parallax also reads "touching" for a finger pointing from afar. The HUD shows how many cameras are in use.
The keys stand in for Vivia's remote; the mouse over the canvas is a stand-in fingertip (no camera needed).
"""
import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter

from .gesture import PinchDetector, PointDetector, pinch_point
from .hand_tracker import Detection
from .projector_surface import ProjectorSurface
from .vivia import ui
from .vivia.pointer import Press
from .vivia.shell import Shell, content_point

log = logging.getLogger(__name__)
FINGER_TIPS = (8, 12, 16, 20, 4)      # index first: it is the pointer
HAND_HOLD_S = 0.2                     # a hand lost for less than this keeps its last pose (Vivia: no cursor flicker)
IDLE_FEED_S = 0.2                     # no camera result for this long: the timer keeps the games' clocks running
READY = "Point your index finger at the screen; hold still on a button to press it."
UNCALIBRATED = "Not calibrated: open the projector screen and press Calibrate Projector (or hold Enter). "
KEYS = (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_M)


class ProjectorVivia(ProjectorSurface):
    paints_canvas = True
    keys = KEYS                       # the canvas forwards these (key, long press?) to `key`

    def __init__(self, shell: Shell, frame_size: tuple[int, int], canvas_size: tuple[int, int],
                 mirror: bool, flip_vertical: bool):
        super().__init__(frame_size, canvas_size, mirror, flip_vertical)
        self.shell = shell
        self.phase, self.message = "play", UNCALIBRATED + READY
        self.point, self.pinch = PointDetector(), PinchDetector()
        self.hand = False                 # a hand (or, dancing, a body) is in view
        self.on_calibrate = lambda: None  # set by the UI: hold Enter
        self.on_mirror = lambda: None     # set by the UI: Down
        self._mouse = None                # canvas point of the mouse standing in for the fingertip
        self._mouse_down = False
        self._last_feed = -1.0
        self._last_hand = None            # (time, landmarks) of the last frame with a hand

    @property
    def wants_pose(self) -> bool:
        """The Mirror dance is showing: the tracker should follow bodies, not hands."""
        return self.shell.app.id == "dance"

    # ---- calibration ----
    def start_calibration(self, now: float | None = None) -> None:
        self._release()
        super().start_calibration(now)

    def _geometry_found(self) -> None:
        self._enter("play", READY)

    def camera_stopped(self) -> None:
        if self.phase != "play":
            self._enter("play", "Calibration interrupted: press Calibrate Projector.")
        self._release()

    def _release(self) -> None:
        self.hand = False
        self.point.update(None)
        self.pinch.update(None)
        Press.reset()
        self.shell.waiting = self.shell.touching = False
        self.shell.dispatch(None, False, 0.0)

    # ---- per frame ----
    def on_detection(self, det: Detection, now: float) -> None:
        if self.phase in ("dark", "markers"):
            if det.frame is not None:
                self._geometry_step(det.frame, now)
            return
        if self.phase != "play":
            return
        self._last_feed = now
        self.shell.calibrated, self.shell.mirror = self.mapper.calibrated, self.mapper.mirror
        if not self.mapper.calibrated and READY in self.message and not self.message.startswith(UNCALIBRATED):
            self.message = UNCALIBRATED + READY          # the camera was mirrored / flipped: the calibration is gone
        if self.wants_pose:
            self.hand = bool(det.poses)
            self.shell.on_poses(det.poses, self.mapper.frame_size[0] / self.mapper.frame_size[1], now)
            return
        self._feed_touch_state(now)
        lm = det.landmarks_px
        if lm is not None:
            self._last_hand = (now, lm)
            self._log_jitter(lm, now)
        elif self._last_hand is not None and now - self._last_hand[0] < HAND_HOLD_S:
            lm = self._last_hand[1]
        tips = None if lm is None else [self._content(lm[i]) for i in FINGER_TIPS]
        hand = tips is not None and None not in tips
        if hand != self.hand:
            log.info("hand %s (camera %d fps)", "back" if hand else "lost", self.shell.fps)
        self.hand = hand
        if not self.hand:
            self.point.update(None)
            self.pinch.update(None)
            self._feed_mouse(now)
        elif self.shell.app.id != "draw":
            self.shell.dispatch(tips[0], False, now, tips)
        elif self.shell.pen_pinch:
            self.shell.dispatch(self._content(pinch_point(lm)), self.pinch.update(lm), now)
        else:
            self.shell.dispatch(tips[0], self.point.update(lm), now)

    def _feed_touch_state(self, now: float) -> None:
        """Two cameras that both see the hand: a fingertip on the wall cuts the hold to a third; else the full hold."""
        touching = self.stereo_touching(now)          # None = one camera, or one of the two has lost the hand
        if bool(touching) != self.shell.touching:
            log.info("wall %s (parallax %.3f)", "touch" if touching else "lift", self.stereo.depth)
        self.shell.cameras = 2 if self.stereo_ready else 1
        self.shell.waiting = self.stereo_ready and touching is None     # both ready, not both seeing the hand yet
        self.shell.touching = bool(touching)
        Press.hold_scale = Press.TWO_CAMERA_HOLD if touching else 1.0

    def _log_jitter(self, lm, now: float) -> None:
        """Once a second: how far the raw index tip wandered (camera px and screen px) and the hand's size in the frame."""
        tips = self._jitter = [(t, p) for t, p in getattr(self, "_jitter", []) if now - t < 1.0] + [(now, lm[8])]
        if now - getattr(self, "_jitter_at", 0.0) < 1.0 or len(tips) < 10:
            return
        self._jitter_at = now
        xs, ys = [p[0] for _, p in tips], [p[1] for _, p in tips]
        cam = max(max(xs) - min(xs), max(ys) - min(ys))
        scr = [self.mapper.map((float(p[0]), float(p[1])), clamp=False) for _, p in tips]
        scr = max(max(s[0] for s in scr) - min(s[0] for s in scr), max(s[1] for s in scr) - min(s[1] for s in scr))
        hand = max(lm[:, 0].max() - lm[:, 0].min(), lm[:, 1].max() - lm[:, 1].min())
        log.info("tip wander over 1 s: %.1f px camera -> %.0f px canvas; hand %.0f px; tip at %.0f,%.0f",
                 cam, scr, hand, lm[8][0], lm[8][1])

    def _content(self, px) -> tuple[float, float] | None:
        """A raw camera point as the shell's normalised content coordinates."""
        m = self.mapper.map((float(px[0]), float(px[1])), clamp=False)
        return None if m is None else content_point(m[0] / self.canvas_size[0], m[1] / self.canvas_size[1])

    # ---- stand-ins: mouse = fingertip, keys = remote ----
    def mouse(self, canvas_point, down: bool) -> None:
        self._mouse, self._mouse_down = canvas_point, down

    def _feed_mouse(self, now: float) -> None:
        m = self._mouse
        p = None if m is None else content_point(m[0] / self.canvas_size[0], m[1] / self.canvas_size[1])
        self.shell.dispatch(p, self._mouse_down, now)

    def tick(self, now: float) -> None:
        """Called ~30 times a second: without camera results the games' clocks (and the mouse) still run."""
        if self.phase == "play" and now - self._last_feed > IDLE_FEED_S and not self.wants_pose:
            if self.hand:
                log.info("no camera result for %.0f ms: cursor dropped", (now - self._last_feed) * 1000)
                self.hand = False
            self._feed_mouse(now)

    def key(self, key: int, long_press: bool) -> None:
        if self.phase != "play":
            return
        shell = self.shell
        if key in (Qt.Key_Return, Qt.Key_Enter):            # OK: tap = new game / clear, hold = calibrate
            self.on_calibrate() if long_press else shell.primary()
        elif key == Qt.Key_Up:                              # tap = pen style (Draw), hold = next game
            shell.next_game() if long_press else shell.toggle_pen()
            self.point.update(None)
            self.pinch.update(None)
        elif key in (Qt.Key_Left, Qt.Key_Right):
            shell.step(-1 if key == Qt.Key_Left else 1)
        elif key == Qt.Key_Down:
            self.on_mirror()
        elif key == Qt.Key_M and long_press:                # MENU: tap = preview, hold = screen-edge frame
            shell.frame_shown = not shell.frame_shown
        elif key == Qt.Key_M:
            shell.preview_shown = not shell.preview_shown

    # ---- what the UI shows ----
    def stats_text(self) -> str:
        return self.stereo.text() if self.stereo_ready else self.stereo_note

    def paint(self, p: QPainter, to_w, scale: float) -> None:
        k = scale * self.canvas_size[0] / ui.SCREEN_W
        p.save()
        p.translate(to_w((0, 0)))
        p.scale(k, k)
        self.shell.paint(p)
        p.restore()
