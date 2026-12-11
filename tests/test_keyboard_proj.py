"""Keyboard on projector: fingertip pauses on a projected key -> character typed; rendering works."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from src import config
from src.keyboard_layout import KEYS
from src.keyboard_proj import ProjectorKeyboard
from src.typing_view import KB_ROW_H, KB_UNIT, KB_X, KB_Y

CANVAS = (config.CANVAS_WIDTH, config.CANVAS_HEIGHT)


def make():
    app = ProjectorKeyboard((640, 480), CANVAS, False, False)
    app.phase = "play"
    app.hold_only = True                                # motion alone; the shadow is tested separately
    app.mapper._homography = np.eye(3)                  # camera px == canvas px
    return app


def key(ch):
    return next(k for k in KEYS if k.char == ch)


def hand_with_tip(wrist, tip, finger=8):
    """A hand whose wrist and palm are at `wrist` (canvas px) and whose `finger` tip is at `tip`."""
    h = [wrist] * 21
    h[finger] = tip
    return h


class Det:
    def __init__(self, hands):
        self.hands, self.frame, self.landmarks_px = hands, np.zeros((480, 640, 3), np.uint8), (np.array(hands[0]) if hands else None)


def centre(ch):
    k = key(ch)
    return KB_X + (k.x + k.w / 2) * KB_UNIT, KB_Y + (k.y + k.h / 2) * KB_ROW_H


def tap(app, ch, t0, wrist_offset=(0, 160)):
    """The wrist stays put; the index finger travels to the key and pauses on it."""
    cx, cy = centre(ch)
    wrist = (cx + wrist_offset[0], cy + wrist_offset[1])
    t = t0
    for i in range(10):
        app.on_detection(Det([hand_with_tip(wrist, (cx, cy - 150 + i * 15))]), t); t += 1 / 30
    for _ in range(12):
        app.on_detection(Det([hand_with_tip(wrist, (cx, cy))]), t); t += 1 / 30
    return t


def test_tapping_keys_types_text():
    app = make()
    t = 0.0
    for ch in "hi":
        t = tap(app, ch, t)
    assert app.session.text.startswith("h") and "i" in app.session.text


def test_a_travelling_hand_types_nothing():
    app = make()
    t = 0.0
    for i in range(40):        # the whole hand sweeps across the keys, its fingertips pausing over several of them
        x = KB_X + 100 + i * 25
        for _ in range(3):
            app.on_detection(Det([[(x, KB_Y + 150)] * 21]), t); t += 1 / 30
    assert app.session.text == ""


def test_two_fingers_in_the_same_moment_type_one_key():
    app = make()
    t = 0.0
    p1, p2 = centre("f"), centre("j")
    wrist = (KB_X + 7 * KB_UNIT, KB_Y + 4.6 * KB_ROW_H)
    for step in range(30):
        lift = 150 if step < 10 else 0
        h = [wrist] * 21
        h[8], h[12] = (p1[0], p1[1] - lift), (p2[0], p2[1] - lift)
        app.on_detection(Det([h]), t); t += 1 / 30
    assert len(app.session.text) <= 1


def test_a_press_needs_the_shadow_to_say_the_fingertip_is_on_the_surface():
    app = make()
    app.hold_only = False
    on_surface = [False]

    class Shadow:                          # stands in for the shadow touch detector
        calibrated = True
        ready = True
        def measure_tips(self, frame, hands, tips):
            return [on_surface[0]] * len(tips)
    app.detector = Shadow()
    t = tap(app, "h", 0.0)                 # the finger pauses on the key but hovers above the surface
    assert app.session.text == ""
    on_surface[0] = True
    tap(app, "h", t + 1.0)                 # now it touches
    assert "h" in app.session.text


def test_paints_without_error():
    QApplication.instance() or QApplication([])
    app = make()
    app.session.text = "hello world"
    img = QImage(1280, 720, QImage.Format_RGB32)
    p = QPainter(img)
    app.paint(p, lambda pt: __import__("PySide6.QtCore", fromlist=["QPointF"]).QPointF(*pt), 1.0)
    p.end()


def test_key_sounds_render_and_play_on_typing():
    import numpy as np
    from src.keyboard_sound import KINDS, kind_of, render
    for kind in KINDS:
        a, b = render(kind, 0), render(kind, 1)
        assert np.isfinite(a).all() and 0.5 < np.max(np.abs(a)) <= 0.81 and not np.array_equal(a, b)
    assert kind_of(" ") == "space" and kind_of("\n") == "big" and kind_of("a") == "key"
    app = make()
    played = []
    app.player = type("P", (), {"play": lambda self, c: played.append(c)})()
    tap(app, "h", 0.0)
    assert played == ["h"]


def test_measure_tips_on_a_real_detector_returns_one_flag_per_fingertip():
    from src.touch_detector import ShadowTouchDetector
    d = ShadowTouchDetector()
    frame = np.full((480, 640, 3), 120, np.uint8)
    for i in range(40):
        d.observe_empty(frame, 10.0 + i)
    assert d.ready and d.set_references(0.0, 1.0)
    hand = np.array([(300 + i, 240 + i) for i in range(21)], np.float32)
    flags = d.measure_tips(frame, [hand, hand + 100], [(0, 8), (1, 8), (1, 12)])
    assert flags == [False, False, False] or all(isinstance(f, bool) for f in flags) and len(flags) == 3
