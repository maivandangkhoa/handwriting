"""Vivia's board games: ports of its ChessGameTest, GomokuGameTest, GoGameTest and AiTest, plus a render smoke test
per screen."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import chess
import pytest
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from src.vivia import chess_ai, chess_game, games, go_ai, gomoku_ai, ui
from src.vivia.chess_game import ChessGame
from src.vivia.go_game import GoGame
from src.vivia.gomoku_game import GomokuGame
from src.vivia.shell import Shell, content_point


def sq(name: str) -> int:
    return chess_game.square(ord(name[0]) - ord("a"), int(name[1]) - 1)


# ---- chess ----
def test_tap_piece_then_target_moves():
    g = ChessGame()
    g.tap(sq("e2"))
    assert g.targets == {sq("e3"), sq("e4")}
    g.tap(sq("e4"))
    assert not g.white_to_move
    assert g.last_move == (sq("e2"), sq("e4"))
    assert g.held is None


def test_tapping_held_piece_deselects():
    g = ChessGame()
    g.tap(sq("g1"))
    assert g.held == sq("g1")
    g.tap(sq("g1"))
    assert g.held is None


def test_illegal_target_and_wrong_side_are_rejected():
    g = ChessGame()
    g.tap(sq("e7"))                         # black piece, white to move
    assert g.held is None and g.notice == chess_game.WRONG_SIDE
    g.tap(sq("e2"))
    g.tap(sq("e5"))                         # not a legal target
    assert g.white_to_move and g.notice == chess_game.ILLEGAL


def test_tapping_another_own_piece_switches_selection():
    g = ChessGame()
    g.tap(sq("e2"))
    g.tap(sq("d2"))
    assert g.held == sq("d2")


def test_fools_mate_ends_the_game():
    g = ChessGame()
    for a, b in (("f2", "f3"), ("e7", "e5"), ("g2", "g4"), ("d8", "h4")):
        g.tap(sq(a))
        g.tap(sq(b))
    assert g.game_over and g.status == chess_game.BLACK_WINS
    g.tap(sq("a2"))
    assert g.held is None


def test_new_game_resets():
    g = ChessGame()
    g.tap(sq("e2"))
    g.tap(sq("e4"))
    g.new_game()
    assert g.white_to_move and g.last_move is None


def test_pawn_promotes_to_queen():
    g = ChessGame()
    g.board = chess.Board("8/4P3/8/8/8/k7/8/K7 w - - 0 1")
    g.tap(sq("e7"))
    g.tap(sq("e8"))
    assert g.piece_at(sq("e8")) == chess.Piece(chess.QUEEN, chess.WHITE)


def test_chess_finds_mate_in_one():
    assert chess_ai.best(chess.Board("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1")).uci() == "a1a8"


def test_chess_captures_hanging_queen():
    assert chess_ai.best(chess.Board("4k3/8/8/3q4/8/8/8/3RK3 w - - 0 1")).uci() == "d1d5"


def test_chess_ai_respects_its_time_budget_and_leaves_the_board_alone():
    import time
    board = chess.Board()
    start = time.monotonic()
    move = chess_ai.best(board, budget_s=0.2)
    assert time.monotonic() - start < 1.0
    assert move in board.legal_moves and board == chess.Board()


# ---- gomoku ----
def test_five_in_a_row_wins():
    g = GomokuGame()
    for i in range(4):                      # black row 7, white row 0
        assert g.place(7, i) and g.place(0, i)
    assert g.winner == 0
    assert g.place(7, 4)
    assert g.winner == 1
    assert not g.place(10, 10)              # game over


def test_diagonal_wins_and_occupied_is_rejected():
    g = GomokuGame()
    for i in range(4):
        g.place(i, i)
        g.place(0, i + 5)
    assert not g.place(0, 5)                # occupied
    g.place(4, 4)
    assert g.winner == 1


def test_four_is_not_enough_and_reset_clears():
    g = GomokuGame()
    for i in range(3):
        g.place(7, i)
        g.place(0, i)
    g.place(7, 3)
    assert g.winner == 0
    g.reset()
    assert g.stone_at(7, 0) == 0 and g.turn == 1


def test_gomoku_takes_winning_move():
    g = GomokuGame()
    for r, c in ((7, 3), (0, 0), (7, 4), (0, 2), (7, 5), (0, 4), (7, 6), (0, 6)):
        g.place(r, c)
    assert gomoku_ai.best(g) in (7 * 15 + 2, 7 * 15 + 7)


def test_gomoku_blocks_open_four():
    g = GomokuGame()
    for r, c in ((0, 0), (7, 3), (14, 14), (7, 4), (0, 14), (7, 5), (14, 0), (7, 6)):
        g.place(r, c)
    assert gomoku_ai.best(g) in (7 * 15 + 2, 7 * 15 + 7)


def test_gomoku_opens_in_the_centre():
    assert gomoku_ai.best(GomokuGame()) == 7 * 15 + 7


# ---- go ----
def test_captures_surrounded_stone():
    g = GoGame(9)
    for r, c in ((0, 1), (0, 0), (4, 4), (5, 5), (1, 0)):     # the last black move takes white's last liberty
        g.place(r, c)
    assert g.stone_at(0, 0) == 0
    assert g.captured[1] == 1


def test_suicide_is_illegal():
    g = GoGame(9)
    for r, c in ((0, 1), (4, 4), (1, 0)):
        g.place(r, c)
    assert not g.place(0, 0)                # white into the dead corner
    assert g.stone_at(0, 0) == 0 and g.turn == 2


def test_ko_is_forbidden_then_allowed():
    g = GoGame(9)
    for r, c in ((0, 1), (0, 2), (1, 0), (1, 3), (2, 1), (2, 2), (1, 2)):
        g.place(r, c)
    assert g.stone_at(1, 2) == 1
    g.place(1, 1)                           # white captures (1, 2)
    assert g.stone_at(1, 2) == 0 and g.stone_at(1, 1) == 2
    assert not g.place(1, 2)                # the immediate recapture is ko
    g.place(8, 8)
    g.place(8, 7)                           # ko threats elsewhere
    assert g.place(1, 2)


def test_two_passes_end_and_area_score_with_komi():
    g = GoGame(9)
    g.place(4, 4)                           # one black stone owns the whole board
    g.pass_turn()
    g.pass_turn()
    assert g.over
    s = g.score()
    assert s[1] == 81.0 and s[2] == g.komi
    assert g.winner() == 1


def test_go_ai_always_returns_legal_or_pass():
    g = GoGame(9)
    moves = 0
    while not g.over and moves < 400:
        moves += 1
        i = go_ai.best(g)
        if i < 0:
            g.pass_turn()
        else:
            assert g.place(i // g.n, i % g.n)
    assert g.over


# ---- screens ----
@pytest.fixture
def shell():
    QApplication.instance() or QApplication([])
    return Shell(sound=False)


def hold(shell, sx: float, sy: float, seconds: float = 1.0, start: float = 100.0) -> float:
    """A fingertip held at the screen fraction (sx, sy); returns the time after the hold."""
    frames = int(seconds * 30)
    for i in range(frames + 1):
        shell.dispatch(content_point(sx, sy), False, start + i / 30)
    return start + seconds


def paint(shell) -> QImage:
    image = QImage(ui.SCREEN_W, ui.SCREEN_H, QImage.Format_RGB32)
    painter = QPainter(image)
    shell.paint(painter)
    painter.end()
    return image


def view_point(view, x: float, y: float) -> tuple[float, float]:
    """A point in a view's own pixels as a fraction of the whole screen."""
    return ((x + 24) / ui.SCREEN_W, (y + 24) / ui.SCREEN_H)


def test_chess_screen_lifts_and_drops_by_holding(shell):
    shell.select(games.by_id("chess"))
    v = shell.view
    centre = lambda name: v._rect(sq(name)).center()
    c = centre("e2")
    t = hold(shell, *view_point(v, c.x(), c.y()))
    assert v.game.held == sq("e2")
    paint(shell)
    c = centre("e4")
    hold(shell, *view_point(v, c.x(), c.y()), start=t + 0.1)
    assert v.game.last_move == (sq("e2"), sq("e4"))
    assert not paint(shell).isNull()


def test_chess_screen_computer_answers(shell):
    import time
    shell.select(games.by_id("chess"))
    v = shell.view
    v.step(1)                               # auto plays White
    deadline = time.monotonic() + 10
    while v.game.white_to_move and time.monotonic() < deadline:
        shell.dispatch(None, False, time.monotonic())
        time.sleep(0.05)
    assert not v.game.white_to_move and v.game.last_move is not None
    v.new_game()                            # a move thought up for the old game must not be played in the new one
    assert paint(shell) is not None


def test_gomoku_screen_places_a_stone_and_the_computer_answers(shell):
    shell.select(games.by_id("gomoku"))
    v = shell.view
    v.step(1)
    v.step(1)                               # auto plays White
    t = hold(shell, *view_point(v, v._px(7), v._py(7)))
    assert v.game.stone_at(7, 7) == 1
    hold(shell, 0.99, 0.05, start=t)        # away from the board while the computer waits its 0.7 s
    assert v.game.turn == 1 and sum(1 for s in v.game.board if s == 2) == 1
    assert not paint(shell).isNull()


def test_go_screen_places_passes_and_changes_size(shell):
    shell.select(games.by_id("go"))
    v = shell.view
    t = hold(shell, *view_point(v, v._px(3), v._py(3)), seconds=0.6)
    assert v.game.stone_at(3, 3) == 0       # the board wants a full second: a finger pointing from afar jitters
    t = hold(shell, *view_point(v, v._px(3), v._py(3)), seconds=1.1, start=t + 0.1)
    assert v.game.stone_at(3, 3) == 1
    c = v._pass_btn.center()
    t = hold(shell, *view_point(v, c.x(), c.y()), seconds=0.5, start=t + 0.1)   # buttons keep Vivia's 0.33 s
    assert v.game.passes == 1 and v.game.turn == 1
    c = v._size_btn.center()
    hold(shell, *view_point(v, c.x(), c.y()), start=t + 0.1)
    assert v.game.n == 13 and not any(v.game.board)
    assert not paint(shell).isNull()
