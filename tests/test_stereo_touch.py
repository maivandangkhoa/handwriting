"""Two-camera touch: camera pose from calibration, and touch vs hover from parallax, on two virtual pinhole cameras."""
import math

import numpy as np
import pytest

from src import camera_pose, config
from src.projector_surface import ProjectorSurface
from src.stereo_touch import StereoTouch

FRAME = (1280, 720)
CANVAS = (1280, 720)
SH = CANVAS[1] / CANVAS[0]


class VirtualCamera:
    """Pinhole camera at `pos` (wall coordinates, canvas widths; z < 0 = in front of the wall) aimed at the canvas centre."""

    def __init__(self, pos, hfov=config.STEREO_HFOV_DEG):
        self.pos = np.array(pos, dtype=float)
        fwd = np.array([0.5, SH / 2, 0.0]) - self.pos
        fwd /= np.linalg.norm(fwd)
        right = np.cross([0.0, 1.0, 0.0], fwd)      # image x
        right /= np.linalg.norm(right)
        down = np.cross(fwd, right)                  # image y
        self.r = np.stack([right, down, fwd])
        self.f = FRAME[0] / 2 / math.tan(math.radians(hfov) / 2)

    def project(self, p):
        c = self.r @ (np.array(p, dtype=float) - self.pos)
        return (self.f * c[0] / c[2] + FRAME[0] / 2, self.f * c[1] / c[2] + FRAME[1] / 2)

    def corners(self):
        return [self.project((x, y, 0.0)) for x, y in [(0, 0), (1, 0), (1, SH), (0, SH)]]


LEFT = VirtualCamera((-0.4, 0.3, -1.2))
RIGHT = VirtualCamera((1.4, 0.2, -1.1))


def test_centre_recovers_where_the_camera_stands():
    c = camera_pose.centre(LEFT.corners(), FRAME, CANVAS)
    assert np.allclose(c, [-0.4, 0.3, 1.2], atol=0.01)


def test_lean_is_the_parallax_of_a_hovering_fingertip():
    a = camera_pose.lean(LEFT.corners(), FRAME, CANVAS)
    assert a == pytest.approx(((0.5 + 0.4) / 1.2, (SH / 2 - 0.3) / 1.2), abs=0.01)
    assert camera_pose.spread(a, camera_pose.lean(RIGHT.corners(), FRAME, CANVAS)) > 1.0


def test_side_by_side_cameras_have_little_spread():
    a = camera_pose.lean(VirtualCamera((0.45, 0.3, -1.2)).corners(), FRAME, CANVAS)
    b = camera_pose.lean(VirtualCamera((0.6, 0.3, -1.2)).corners(), FRAME, CANVAS)
    assert camera_pose.spread(a, b) < config.STEREO_MIN_SPREAD


class _Surface(ProjectorSurface):
    def _geometry_found(self):
        pass


class _Det:
    def __init__(self, tip, at):
        self.tip_px, self.taken_at = tip, at


def calibrated_surface(b=RIGHT):
    s = _Surface(FRAME, CANVAS, mirror=False, flip_vertical=False)
    s.peer.calibrate(b.corners())                 # both cameras: where they see the canvas corners
    s.mapper.calibrate(LEFT.corners())
    s._orient_stereo()
    return s


def feed(s, point, t):
    """The fingertip at wall point `point` (x, y, z) seen by both cameras at time t."""
    s.feed_touch("A", _Det(LEFT.project(point), t), t)
    s.feed_touch("B", _Det(RIGHT.project(point), t + 0.01), t + 0.012)


def run(s, points, t0=0.0, dt=1 / 30):
    t = t0
    for p in points:
        feed(s, p, t)
        t += dt
    return t


def test_touch_presses_after_the_hold_and_hover_does_not():
    s = calibrated_surface()
    t = run(s, [(0.5, 0.3, -0.08)] * 6)          # 8 cm in front of the wall
    assert s.stereo_touching(t) is False
    t = run(s, [(0.5, 0.3, -0.003)] * 3, t)       # on the wall
    assert s.stereo.touching
    assert s.stereo_touching(t) is False          # not held long enough yet
    t = run(s, [(0.5, 0.3, -0.003)] * 4, t)
    assert s.stereo_touching(t) is True
    t = run(s, [(0.5, 0.3, -0.06)] * 3, t)        # lifted
    assert s.stereo_touching(t) is False


def test_a_small_lift_ends_a_touch_and_the_next_tap_presses_again():
    s = calibrated_surface()
    t = run(s, [(0.3, 0.2, -0.002)] * 8)
    assert s.stereo.touching
    t = run(s, [(0.3, 0.2, -0.035)] * 3, t)       # a 3.5 cm tap lift: below LEAVE, above low + RISE
    assert not s.stereo.touching
    run(s, [(0.3, 0.2, -0.002)] * 3, t)
    assert s.stereo.touching


def test_one_camera_losing_the_hand_falls_back():
    s = calibrated_surface()
    t = run(s, [(0.5, 0.3, -0.002)] * 8)
    for _ in range(12):                            # only camera A sees the hand for 0.4 s
        s.feed_touch("A", _Det(LEFT.project((0.5, 0.3, -0.002)), t), t)
        s.feed_touch("B", _Det(None, t), t)
        t += 1 / 30
    assert s.stereo_touching(t) is None            # the app uses its one-camera touch


def test_cameras_too_close_disable_stereo():
    s = calibrated_surface(b=VirtualCamera((-0.25, 0.3, -1.2)))    # 15 cm from the left camera
    assert not s.stereo_ready and "too similar" in s.stereo_note


def test_pairs_are_matched_by_capture_time_not_arrival():
    st = StereoTouch()
    st.orient((1.0, 0.0))
    st.update("B", (0.50, 0.3), taken_at=1.000, now=1.010)
    st.update("B", (0.60, 0.3), taken_at=1.033, now=1.043)
    st.update("A", (0.50, 0.3), taken_at=1.001, now=1.050)   # late answer for an old frame: pairs with B@1.000
    assert st.depth == pytest.approx(0.0, abs=1e-6)


def test_calibration_finds_the_canvas_in_both_cameras():
    """The same dark / disc frames, seen by the left and the right camera, calibrate both and turn the stereo on."""
    import cv2
    from src.drawing import DrawingState
    from src.hand_tracker import Detection
    from src.projector_draw import ProjectorDraw

    canvas_px = np.float32([(0, 0), (CANVAS[0], 0), CANVAS, (0, CANVAS[1])])

    def seen_by(cam, app):
        img = np.zeros((CANVAS[1], CANVAS[0], 3), np.uint8)
        if app.pattern == "markers":
            for x, y in app.markers:
                cv2.circle(img, (int(x), int(y)), int(app.marker_radius), (255, 255, 255), -1, cv2.LINE_AA)
        h = cv2.getPerspectiveTransform(canvas_px, np.float32(cam.corners()))
        return (cv2.warpPerspective(img, h, FRAME).astype(np.float32) * 0.8 + 40).astype(np.uint8)

    app = ProjectorDraw(DrawingState(), FRAME, CANVAS, False, False)
    app.peer_source = lambda: (0, seen_by(RIGHT, app))
    app.start_calibration(0.0)
    t = 0.0
    for _ in range(int(config.PROJECTOR_PHASE_S * 30) * 2 + 4 + 2 * config.PROJECTOR_CALIB_FRAMES):
        app.on_detection(Detection(None, 0, 0.0, frame=seen_by(LEFT, app)), t)
        t += 1 / 30
    assert app.drawing and app.stereo_ready, app.message
    mapped = app.peer.map(RIGHT.project((0.7, 0.4, 0.0)), clamp=False)
    assert math.dist(mapped, (0.7 * CANVAS[0], 0.4 * CANVAS[0])) < 4
