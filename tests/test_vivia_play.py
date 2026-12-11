"""Vivia screens: colouring, piano, keyboard, mirror dance (smoke + behaviour), and the dance stage (Vivia's DanceTest)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from src.vivia import games, ui
from src.vivia.dance_stage import Stage
from src.vivia.shell import CONTENT, VIEW_H, Shell

WIDE = 16 / 9


@pytest.fixture
def shell():
    QApplication.instance() or QApplication([])
    return Shell(sound=False)


def open_game(shell, game_id):
    shell.select(games.by_id(game_id))
    return shell.view


def at(view_pt):
    """A point in a game view's pixels as the normalised content coordinates Shell.dispatch takes."""
    return (view_pt[0] / CONTENT.width(), view_pt[1] / CONTENT.height())


def hold(shell, view_pt, seconds=1.0, t0=10.0, tips=None):
    for i in range(int(seconds * 30) + 1):
        shell.dispatch(at(view_pt), False, t0 + i / 30, tips)
    return t0 + seconds


def paint(shell) -> QImage:
    image = QImage(ui.SCREEN_W, ui.SCREEN_H, QImage.Format_RGB32)
    painter = QPainter(image)
    shell.paint(painter)
    painter.end()
    return image


def pose(moves=None, visibility=1.0):
    """A standing figure in the middle of the frame; `moves` overrides landmark index -> (x, y)."""
    base = {0: (0.5, 0.2), 11: (0.45, 0.35), 12: (0.55, 0.35), 13: (0.4, 0.45), 14: (0.6, 0.45), 15: (0.38, 0.55),
            16: (0.62, 0.55), 23: (0.47, 0.6), 24: (0.53, 0.6), 25: (0.47, 0.75), 26: (0.53, 0.75), 27: (0.47, 0.9),
            28: (0.53, 0.9)}
    base.update(moves or {})
    out = np.zeros((33, 3), dtype=np.float32)
    out[:, 2] = visibility
    for i, (x, y) in base.items():
        out[i, :2] = (x, y)
    return out


# ---- colouring ----
def test_colouring_sweep_inside_a_part_leaves_paint_and_stays_inside_it(shell):
    view = open_game(shell, "color")
    size, ox, oy = view._size, view._ox, view._oy
    head = (ox + size * 0.5, oy + size * 0.62)            # the cat's head, below the eyes
    for i in range(20):
        shell.dispatch(at((head[0] - size * 0.1 + i * size * 0.01, head[1])), False, 10 + i / 30)
    px = lambda x, y: view._strokes.pixelColor(int(x), int(y))
    assert px(*head).alpha() > 200 and px(*head).red() > 200        # first palette colour is red
    shell.dispatch(at((ox + size * 0.02, oy + size * 0.02)), False, 11.0)    # off every part: nothing painted there
    assert px(ox + size * 0.02, oy + size * 0.02).alpha() == 0
    paint(shell)


def test_colouring_buttons_and_swatches_respond_to_a_hold(shell):
    view = open_game(shell, "color")
    centre, _ = view._swatches[4]
    t = hold(shell, centre, 0.5)
    assert view._color == 4
    shell.dispatch(None, False, t + 0.1)
    hold(shell, (view._next.center().x(), view._next.center().y()), 0.5, t0=t + 1)
    assert view.animal.name == "animal_fish"
    view.step(-1)
    assert view.animal.name == "animal_cat"


# ---- piano ----
def test_piano_plays_a_key_once_per_entry_and_all_fingers_play(shell):
    view = open_game(shell, "piano")
    played = []
    view.synth.play = played.append
    white = lambda i: (view._left + (i + 0.5) * view._kw, view._top + view._wh * 0.9)
    hold(shell, white(0), 0.5)
    assert played == [60]                                  # C4, once, however long the finger stays
    shell.dispatch(None, False, 11.0)
    black = (view._left + view._kw, view._top + view._bh * 0.5)      # C#4, between the first two white keys
    hold(shell, white(2), 0.2, t0=12.0, tips=[at(white(2)), at(white(4)), at(black)])
    assert played == [60, 64, 67, 61]
    paint(shell)


# ---- keyboard ----
def test_keyboard_types_the_held_key_and_repeats(shell):
    view = open_game(shell, "keys")
    key = dict(view.keys)
    centre = lambda label: (key[label].center().x(), key[label].center().y())
    t = hold(shell, centre("Q"), 0.5)
    assert view.typed == "Q"
    hold(shell, centre("Q"), 1.3, t0=t)                    # still holding: repeats after REPEAT_S + the dwell
    assert view.typed == "QQ"
    shell.dispatch(None, False, 20.0)
    hold(shell, centre("A"), 0.5, t0=21.0)
    hold(shell, centre("⌫"), 0.5, t0=22.0)
    assert view.typed == "QQ"
    shell.primary()
    assert view.typed == ""
    paint(shell)


# ---- mirror dance ----
def test_dance_draws_the_dancer_and_the_paw_points_at_the_menu(shell):
    view = open_game(shell, "dance")
    for i in range(30):
        shell.on_poses([pose()], WIDE, 10 + i / 30)
    assert view.stage.dancer is not None
    reach = pose({16: (0.95, 0.5)})                        # right wrist far right in the camera = far left on the stage
    paw = view.on_poses([reach], WIDE, 11.1)
    assert paw is not None and paw[0] < 0.2 and 0 < paw[1] < 1
    shell.step(1)
    assert view.song == 2
    shell.primary()
    assert view.stage.dancer.character == 1
    image = paint(shell)
    assert image.pixelColor(int(CONTENT.left() + CONTENT.width() * 0.6), int(CONTENT.top() + VIEW_H * 0.95)).blue() > 60
    shell.select(games.by_id("draw"))                      # leaving the dance must not fail (music off)


def test_the_character_mirrors_the_person():
    s = Stage(4)
    s.update([pose({16: (0.8, 0.5)})], WIDE, 1.0)          # the person's right wrist, far right in the camera image
    assert s.dancer.joints["r_wrist"][0] < s.width / 2     # shows on the left, like a mirror


def test_a_faint_joint_keeps_its_last_position():
    s = Stage(4)
    s.update([pose()], WIDE, 1.0)
    before = s.dancer.joints["l_wrist"]
    p = pose()
    p[15] = (0.1, 0.1, 0.1)
    s.update([p], WIDE, 1.1)
    assert s.dancer.joints["l_wrist"] == before


def test_raising_both_hands_for_a_second_changes_the_character_once():
    s = Stage(4)
    up = pose({15: (0.4, 0.05), 16: (0.6, 0.05)})
    for i in range(40):
        s.update([up], WIDE, 1.0 + i * 0.05)
    assert s.dancer.character == 1
    s.update([pose()], WIDE, 4.0)
    assert s.dancer.progress == 0 and s.dancer.character == 1


def test_the_character_leaves_when_nobody_is_seen_and_a_lone_hand_is_nobody():
    s = Stage(4)
    s.update([pose()], WIDE, 1.0)
    s.update([], WIDE, 3.0)
    assert s.dancer is None
    faint = pose()
    faint[[11, 12, 23, 24], 2] = 0.2
    s.update([faint, pose({11: (0.49, 0.35), 12: (0.51, 0.35)})], WIDE, 4.0)     # faint torso; shoulders 2 % apart
    assert s.dancer is None


def test_ok_cycles_the_animal_and_it_is_kept_when_the_dancer_returns():
    s = Stage(4)
    s.update([pose()], WIDE, 1.0)
    s.next_character()
    assert s.dancer.character == 1
    s.update([], WIDE, 3.0)
    s.update([pose()], WIDE, 4.0)
    assert s.dancer.character == 1


def test_the_paw_is_the_wrist_nearest_the_left_edge():
    s = Stage(4)
    s.update([pose({16: (0.9, 0.5)})], WIDE, 1.0)
    assert s.paw() == s.dancer.joints["r_wrist"]


def test_the_dancers_paw_held_on_a_menu_entry_opens_that_game(shell):
    open_game(shell, "dance")
    row = shell.menu._rect(0).center()                     # "Draw", in content pixels
    x, y = 1 - row.x() / CONTENT.width(), row.y() / VIEW_H   # 16:9 camera: the stage fills the view width
    reach = pose({16: (x, y)})
    for i in range(45):
        shell.on_poses([reach], CONTENT.width() / VIEW_H, 10 + i / 30)
    assert shell.app.id == "draw"
