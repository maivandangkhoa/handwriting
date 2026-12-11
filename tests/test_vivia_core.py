"""Vivia's screen on this machine: pointer / dwell (ports of Vivia's DwellTest, PointerTest, ScoresTest), the menu,
the shell routing, and the projector app driving it from camera detections."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np   # noqa: E402
import pytest        # noqa: E402
from PySide6.QtCore import Qt   # noqa: E402
from PySide6.QtGui import QImage, QPainter   # noqa: E402
from PySide6.QtWidgets import QApplication   # noqa: E402

from src.hand_tracker import Detection   # noqa: E402
from src.projector_vivia import ProjectorVivia   # noqa: E402
from src.vivia import games, strings, ui   # noqa: E402
from src.vivia.mole_game import MoleGame   # noqa: E402
from src.vivia.pointer import Dwell, Pointer, Press   # noqa: E402
from src.vivia.shell import CONTENT, Shell, content_point   # noqa: E402
from src.vivia.view import Scores, Store   # noqa: E402


@pytest.fixture(autouse=True)
def _clean():
    QApplication.instance() or QApplication([])
    Press.reset()
    strings.set_language("en")
    yield
    Press.reset()
    strings.set_language("en")


# ---- Dwell / Pointer ----
def test_dwell_fires_once_after_hold_and_rearms_after_leaving():
    d = Dwell(0.2, 10)
    assert not d.update((0, 0), 0.0)
    assert not d.update((3, 0), 0.1)
    assert d.update((3, 0), 0.21)
    assert not d.update((3, 0), 1.0)          # still there: no second fire
    assert not d.update((50, 0), 1.1)         # left the radius: re-armed, new hold
    assert d.update((50, 0), 1.31)


def test_dwell_restarts_when_moved_or_lost():
    d = Dwell(0.2, 10)
    d.update((0, 0), 0.0)
    assert not d.update((20, 0), 0.15)        # moved away: the hold starts over
    assert not d.update((20, 0), 0.3)
    assert d.update((20, 0), 0.36)
    d.update(None, 0.4)
    assert d.anchor is None and d.progress == 0


def test_two_cameras_shorten_the_hold_and_a_wall_touch_presses_at_once():
    d = Dwell(0.3, 10)
    Press.hold_scale = Press.TWO_CAMERA_HOLD
    d.update((0, 0), 0.0)
    assert d.update((0, 0), 0.11)
    Press.touched_at = 5.0
    assert d.update((100, 0), 5.05) and d.by_touch
    assert not d.update((100, 0), 5.1)        # the same touch counts once


def test_pointer_clicks_the_target_under_the_hold_once():
    clicks = []
    ptr = Pointer(0.2, radius=20)
    ptr.rect(ui.rect(0, 0, 100, 100), lambda: clicks.append("a"))
    ptr.circle((300, 300), 30, lambda: clicks.append("b"))
    for i in range(20):
        ptr.update((0.05, 0.05), 1000, 1000, i * 0.05)
    assert clicks == ["a"]
    for i in range(20):
        ptr.update((0.3, 0.3), 1000, 1000, 2 + i * 0.05)
    assert clicks == ["a", "b"]


def test_scores_keep_the_best():
    s = Scores(Store())
    assert s.best("mole") is None
    assert not s.record("mole", 0)
    assert s.record("mole", 5) and not s.record("mole", 3) and s.record("mole", 7)
    assert s.best("mole") == 7
    assert s.record("memory", 20, lower_is_better=True) and s.record("memory", 12, lower_is_better=True)
    assert not s.record("memory", 15, lower_is_better=True)


def test_strings_follow_the_language():
    assert strings.tr("game_chess") == "Chess"
    strings.set_language("vi")
    assert strings.tr("game_chess") != "Chess"
    assert "7" in strings.tr("score_label", 7)
    assert len(strings.tr("calib_corners")) == 4


def test_mole_rules():
    import random
    g = MoleGame(random.Random(1))
    g.start(0.0)
    g.tick(1.0)
    assert g.mole >= 0
    assert not g.touch((g.mole + 1) % 9)
    assert g.touch(g.mole) and g.score == 1 and g.mole == -1
    g.tick(61.0)
    assert g.over and g.time_left() == 0


# ---- shell ----
def _menu_point(i: int, shell: Shell):
    r = shell.menu._rect(i)
    return (r.center().x() / CONTENT.width(), r.center().y() / CONTENT.height())


def _hold(shell: Shell, p, seconds: float, t0: float = 100.0, down: bool = False) -> float:
    t = t0
    for _ in range(int(seconds * 30) + 1):
        shell.dispatch(p, down, t)
        t += 1 / 30
    return t


def test_holding_on_a_menu_entry_opens_that_game():
    store = Store()
    shell = Shell(store, sound=False)
    assert shell.app.id == "draw"
    _hold(shell, _menu_point(7, shell), 0.8)
    assert shell.app.id == "mole" and store.get("lastGame") == "mole"
    assert Shell(store, sound=False).app.id == "mole"       # remembered


def test_holding_on_a_flag_changes_the_language():
    shell = Shell(sound=False)
    r = shell.menu._flag_rect(1)
    _hold(shell, (r.center().x() / CONTENT.width(), r.center().y() / CONTENT.height()), 0.8)
    assert strings.language() == "vi" and shell.menu.language == "vi"
    assert shell.menu.items[0] == strings.tr("game_draw")


def test_drawing_needs_the_pen_down_and_ok_clears():
    shell = Shell(sound=False)
    t = _hold(shell, content_point(0.4, 0.4), 0.2, down=True)
    _hold(shell, content_point(0.5, 0.5), 0.2, t, down=True)
    assert len(shell.view._strokes) == 1
    shell.primary()
    assert not shell.view._strokes
    _hold(shell, content_point(0.5, 0.5), 0.2, down=False)
    assert not shell.view._strokes


def test_every_game_paints():
    shell = Shell(sound=False)
    image = QImage(ui.SCREEN_W // 2, ui.SCREEN_H // 2, QImage.Format_RGB32)
    for game in games.ALL:
        shell.select(game)
        _hold(shell, content_point(0.5, 0.5), 0.3)
        p = QPainter(image)
        p.scale(0.5, 0.5)
        shell.paint(p)
        p.end()
        assert shell.hud_text()


# ---- projector app ----
def _hand(tip):
    """21 raw-frame points: every landmark at `tip` except a wrist and knuckle behind it (index pointing up)."""
    lm = np.tile(np.array(tip, dtype=np.float32), (21, 1))
    lm[0] = (tip[0], tip[1] + 200)
    lm[5] = (tip[0], tip[1] + 120)
    return lm


def _app():
    shell = Shell(sound=False)
    return ProjectorVivia(shell, (1280, 720), (1280, 720), mirror=False, flip_vertical=False), shell


def test_fingertip_from_the_camera_drives_the_menu_uncalibrated():
    app, shell = _app()
    r = shell.menu._rect(7)
    sx = (CONTENT.left() + r.center().x()) / ui.SCREEN_W
    sy = (CONTENT.top() + r.center().y()) / ui.SCREEN_H
    lm = _hand((sx * 1280, sy * 720))
    for i in range(30):
        app.on_detection(Detection(lm, 1, 1.0, hands=[lm], frame=None), 10 + i / 30)
    assert app.hand and shell.app.id == "mole"


def test_keys_stand_in_for_the_remote():
    app, shell = _app()
    calibrations = []
    app.on_calibrate = lambda: calibrations.append(1)
    app.key(Qt.Key_Up, True)
    assert shell.app.id == "chess"
    app.key(Qt.Key_Return, True)
    assert calibrations == [1]
    app.key(Qt.Key_M, True)
    assert shell.frame_shown


def test_mouse_stands_in_for_the_fingertip_without_a_camera():
    app, shell = _app()
    r = shell.menu._rect(1)
    app.mouse(((CONTENT.left() + r.center().x()) / ui.SCREEN_W * 1280,
               (CONTENT.top() + r.center().y()) / ui.SCREEN_H * 720), False)
    for i in range(30):
        app.tick(10 + i / 30)
    assert shell.app.id == "chess"


def test_dance_switches_the_tracker_to_bodies():
    app, shell = _app()
    shell.select(games.by_id("dance"))
    assert app.wants_pose


def test_a_hand_missing_for_a_frame_keeps_the_cursor():
    app, shell = _app()
    lm = _hand((640, 360))
    app.on_detection(Detection(lm, 1, 1.0, hands=[lm]), 10.0)
    app.on_detection(Detection(None, 0, 1.0), 10.1)
    assert app.hand
    app.on_detection(Detection(None, 0, 1.0), 10.35)
    assert not app.hand


def test_two_cameras_on_the_wall_cut_the_hold_to_a_third_and_the_hud_says_so(monkeypatch):
    app, shell = _app()
    lm = _hand((640, 360))
    ready = [False]
    monkeypatch.setattr(ProjectorVivia, "stereo_ready", property(lambda s: ready[0]))
    app.stereo_touching = lambda now: None                 # one camera
    app.on_detection(Detection(lm, 1, 1.0, hands=[lm]), 10.0)
    assert Press.hold_scale == 1.0 and "Cameras: 1" in shell.hud_text()
    ready[0] = True                                        # both calibrated, only one sees the hand
    app.on_detection(Detection(None, 0, 1.0), 10.1)
    assert "Cameras: 2 (waiting for the hand)" in shell.hud_text()
    app.stereo_touching = lambda now: False                # both see it, finger off the wall
    app.on_detection(Detection(lm, 1, 1.0, hands=[lm]), 10.2)
    assert Press.hold_scale == 1.0 and "Cameras: 2" in shell.hud_text() and "(waiting" not in shell.hud_text()
    app.stereo_touching = lambda now: True                 # on the wall: a third, but never an instant press
    app.on_detection(Detection(lm, 1, 1.0, hands=[lm]), 10.3)
    assert Press.hold_scale == Press.TWO_CAMERA_HOLD and Press.touched_at < 0
    assert "Cameras: 2 (on the wall" in shell.hud_text()
