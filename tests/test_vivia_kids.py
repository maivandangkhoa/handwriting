"""Vivia's kids' games: bubbles, memory, connect the dots, counting, shapes (ports of Vivia's unit tests) and a
render smoke test per screen."""
import os
import random

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from src.vivia import count_game, games, shapes_game, ui
from src.vivia.bubble_game import BubbleGame
from src.vivia.count_game import CountGame
from src.vivia.dots_game import PICTURES, DotsGame
from src.vivia.memory_game import Flip, MemoryGame
from src.vivia.shapes_game import ShapesGame
from src.vivia.shell import Shell, content_point


# ---- bubbles ----
def test_bubble_correct_touch_scores_and_changes_target():
    g = BubbleGame(random.Random(1))
    t = g.target
    assert g.touch(t) and g.score == 1 and g.target != t


def test_bubble_wrong_touch_has_no_penalty():
    g = BubbleGame(random.Random(2))
    t = g.target
    assert not g.touch(next(s for s in g.symbols if s != t))
    assert g.score == 0 and g.target == t


def test_bubble_mode_toggle_switches_symbols_and_resets():
    g = BubbleGame(random.Random(3))
    g.touch(g.target)
    g.toggle_mode()
    assert g.numbers and g.score == 0 and g.target.isdigit()
    assert all(g.random_symbol().isdigit() for _ in range(50))


# ---- memory ----
def _partner(g, i):
    return next(j for j in range(g.size) if j != i and g.deck[j] == g.deck[i])


def _other(g, i):
    return next(j for j in range(g.size) if g.deck[j] != g.deck[i])


def test_memory_deck_has_two_of_each_symbol_and_shuffles():
    g = MemoryGame(6, random.Random(1))
    assert len(g.deck) == 12 and all(g.deck.count(s) == 2 for s in range(6))
    assert MemoryGame(6, random.Random(2)).deck != g.deck


def test_memory_match_stays_up():
    g = MemoryGame(6, random.Random(3))
    assert g.flip(0) is Flip.FIRST
    assert g.flip(_partner(g, 0)) is Flip.MATCH
    assert g.is_matched(0) and g.moves == 1 and not g.mismatch_pending


def test_memory_mismatch_blocks_until_resolved():
    g = MemoryGame(6, random.Random(4))
    g.flip(0)
    o = _other(g, 0)
    assert g.flip(o) is Flip.MISMATCH and g.mismatch_pending
    assert g.flip(_partner(g, 0)) is Flip.IGNORED
    g.resolve_mismatch()
    assert not g.is_face_up(0) and not g.is_face_up(o) and not g.mismatch_pending
    assert g.flip(0) is Flip.FIRST


def test_memory_same_card_twice_ignored_and_win_and_reset():
    g = MemoryGame(6, random.Random(5))
    assert g.flip(0) is Flip.FIRST and g.flip(0) is Flip.IGNORED
    g.flip(_partner(g, 0))
    for i in range(g.size):
        if not g.is_matched(i):
            g.flip(i)
            g.flip(_partner(g, i))
    assert g.won and g.moves == 6
    assert g.flip(0) is Flip.IGNORED
    g.reset()
    assert not g.won and g.moves == 0


# ---- connect the dots ----
def test_dots_picture_data_is_valid():
    assert len(PICTURES) >= 5
    for pic in PICTURES:
        assert 8 <= len(pic.points) <= 14
        assert all(0 <= x <= 1 and 0 <= y <= 1 for x, y in pic.points)


def test_dots_must_touch_in_order():
    g = DotsGame()
    assert g.next == 0
    assert not g.touch(3) and not g.touch(1)
    assert g.touch(0) and g.next == 1 and not g.touch(0)


def test_dots_completes_after_last_dot():
    g = DotsGame()
    for i in range(g.count):
        assert not g.done and g.touch(i)
    assert g.done and not g.touch(g.count)


def test_dots_step_wraps_and_resets():
    g = DotsGame()
    g.touch(0)
    g.step(-1)
    assert g.index == len(g.pictures) - 1 and g.next == 0
    g.next_picture()
    assert g.index == 0


# ---- counting ----
def test_count_questions_are_well_formed():
    g = CountGame(random.Random(1))
    for _ in range(300):
        assert 1 <= g.count <= g.level
        assert len(g.options) == 3 == len(set(g.options))
        assert all(1 <= o <= 10 for o in g.options) and g.options.count(g.count) == 1
        assert len(g.xs) == g.count == len(g.ys)
        assert all(0 <= v <= 1 for v in g.xs + g.ys)
        g.answer(g.options.index(g.count))
        g.next()


def test_count_objects_do_not_share_a_cell():
    g = CountGame(random.Random(2))
    for _ in range(100):
        cells = [int(y * count_game.ROWS) * count_game.COLS + int(x * count_game.COLS) for x, y in zip(g.xs, g.ys)]
        assert len(cells) == len(set(cells))
        g.next()


def test_count_correct_scores_and_wrong_is_free_and_greys_out():
    g = CountGame(random.Random(3))
    bad = next(i for i, o in enumerate(g.options) if o != g.count)
    assert not g.answer(bad) and g.is_wrong(bad) and g.score == 0
    assert not g.answer(bad)
    assert g.answer(g.options.index(g.count)) and g.score == 1


def test_count_level_grows_slowly_and_caps():
    g = CountGame(random.Random(4))
    assert g.level == 3
    prev = g.level
    for _ in range(40):
        g.answer(g.options.index(g.count))
        g.next()
        assert prev <= g.level <= prev + 1
        prev = g.level
    assert g.level == 10


def test_count_new_question_changes_count_and_kind():
    g = CountGame(random.Random(5))
    for _ in range(50):
        c, k = g.count, g.kind
        g.next()
        assert g.count != c and g.kind != k


# ---- shapes ----
def _check(q):
    assert len(q.options) == shapes_game.OPTIONS == len(set(q.options))
    assert sum(q.matches(o) for o in q.options) == 1
    assert q.matches(q.options[q.answer])


def test_shapes_every_question_has_exactly_one_match():
    g = ShapesGame(random.Random(7))
    for _ in range(500):
        _check(g.question)
        g.next()
    for _ in range(500):
        _check(g.question)
        g.choose(g.question.answer)


def test_shapes_starts_single_attribute_then_both():
    g = ShapesGame(random.Random(1))
    for _ in range(shapes_game.EASY_QUESTIONS):
        assert g.level == 0 and (g.question.shape is None) != (g.question.colour is None)
        assert g.choose(g.question.answer)
    assert g.level == 1
    for _ in range(50):
        assert g.question.shape is not None and g.question.colour is not None
        g.next()


def test_shapes_wrong_choice_no_penalty_keeps_question():
    g = ShapesGame(random.Random(2))
    q = g.question
    assert not g.choose((q.answer + 1) % shapes_game.OPTIONS)
    assert g.score == 0 and g.question is q


def test_shapes_correct_scores():
    g = ShapesGame(random.Random(3))
    assert g.choose(g.question.answer) and g.score == 1


# ---- screens ----
def _paint(shell) -> QImage:
    image = QImage(ui.SCREEN_W, ui.SCREEN_H, QImage.Format_RGB32)
    painter = QPainter(image)
    shell.paint(painter)
    painter.end()
    return image


@pytest.mark.parametrize("game_id", ["bubble", "memory", "dots", "count", "shapes"])
@pytest.mark.parametrize("lang", ["en", "vi", "ko"])
def test_screen_takes_a_held_fingertip_and_paints(game_id, lang):
    QApplication.instance() or QApplication([])
    shell = Shell(sound=False)
    try:
        shell.set_language(lang)
        shell.select(games.by_id(game_id))
        for spot in ((0.5, 0.5), (0.3, 0.7), (0.9, 0.3)):
            for i in range(31):
                shell.dispatch(content_point(*spot), False, 100.0 + i / 30)
            assert not _paint(shell).isNull()
        shell.primary()
        shell.step(1)
        shell.dispatch(None, False, 102.0)
        assert not _paint(shell).isNull()
    finally:
        shell.set_language("en")


def test_memory_card_flips_after_a_hold():
    QApplication.instance() or QApplication([])
    shell = Shell(sound=False)
    shell.select(games.by_id("memory"))
    view = shell.view
    c = view._cards[0].center()
    point = (c.x() / view.width, c.y() / view.height)
    for i in range(20):
        view.update(point, 10.0 + i / 30)
    assert view.game.is_face_up(0)


def test_dots_fingertip_on_first_dot_reaches_it():
    QApplication.instance() or QApplication([])
    shell = Shell(sound=False)
    shell.select(games.by_id("dots"))
    view = shell.view
    x, y = view._dot(0)
    view.update((x / view.width, y / view.height), 10.0)
    assert view.game.reached == 1
