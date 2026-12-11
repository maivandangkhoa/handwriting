"""Go (19 / 13 / 9) for two players taking turns (port of Vivia's GoView.kt): hold the fingertip over an intersection
to place a stone; Board size / Auto / Pass / New game buttons on the right."""
from PySide6.QtGui import QPainter

from . import go_ai, ui
from .go_game import GoGame
from .stone_board import AUTO_LABELS, StoneBoardView
from .strings import tr

SIZES = (19, 13, 9)
STARS = {9: (2, 4, 6), 13: (3, 6, 9), 19: (3, 9, 15)}


class GoView(StoneBoardView):
    title_key = "game_go"
    hint_key = "hint_go"
    POINTER_RADIUS = 0.4
    LINE, STAR = 0.03, 0.08
    STONE, STONE_RIM = 0.46, 0.025
    LAST_LINE, LAST_RADIUS = 0.06, 0.17
    ARC = 0.07

    def __init__(self, shell):
        super().__init__(shell, GoGame())
        self._size_btn = self._auto_btn = self._pass_btn = self._new_btn = ui.rect(0, 0, 0, 0)

    def _layout_buttons(self, left: float, right: float, button_h: float) -> None:
        at = lambda k: ui.rect(left, self._oy + self._size * k, right, self._oy + self._size * k + button_h)
        self._size_btn, self._auto_btn, self._pass_btn, self._new_btn = at(0.34), at(0.47), at(0.60), at(0.73)
        self._ptr.rect(self._new_btn, self.primary)
        self._ptr.rect(self._size_btn, self._cycle_size)
        self._ptr.rect(self._auto_btn, lambda: self.step(1))
        self._ptr.rect(self._pass_btn, self._pass)

    def _cycle_size(self) -> None:
        self.game = GoGame(SIZES[(SIZES.index(self.game.n) + 1) % len(SIZES)])
        self.on_size_changed(self.width, self.height)
        self.primary()

    def _pass(self) -> None:
        self.game.pass_turn()
        self._maybe_auto_move()

    def _stars(self) -> tuple:
        return STARS[self.game.n]

    def _finished(self) -> bool:
        return self.game.over

    def _human_move(self, r: int, c: int) -> None:
        if self.game.place(r, c):
            self._maybe_auto_move()

    def _computer_move(self) -> None:
        i = go_ai.best(self.game)
        if i >= 0:
            self.game.place(i // self.game.n, i % self.game.n)
        else:
            self.game.pass_turn()

    def _draw_panel(self, p: QPainter) -> None:
        g, cursor, dwell = self.game, self._ptr.cursor, self._ptr.dwell
        x, oy, size = self._auto_btn.left(), self._oy, self._size
        s = g.score()
        if g.over:
            status = tr("go_black_wins_by", s[1] - s[2]) if g.winner() == 1 else tr("go_white_wins_by", s[2] - s[1])
        elif g.passes == 1:
            status = tr("go_black_passed" if g.turn == 1 else "go_white_passed")
        else:
            status = tr("black_to_move" if g.turn == 1 else "white_to_move")
        ui.text(p, status, x, oy + size * 0.10, size * 0.05, align="left")
        ui.text(p, tr("go_captures", g.captured[1], g.captured[2]), x, oy + size * 0.19, size * 0.04, "#B0B0B0", align="left")
        ui.text(p, tr("go_score", s[1], s[2]), x, oy + size * 0.26, size * 0.04, "#B0B0B0", align="left")
        ui.button(p, self._size_btn, tr("go_board", g.n), cursor, dwell)
        ui.button(p, self._auto_btn, tr(AUTO_LABELS[self._auto]), cursor, dwell, active=self._auto != 0)
        ui.button(p, self._pass_btn, tr("go_pass"), cursor, dwell)
        ui.button(p, self._new_btn, tr("new_game"), cursor, dwell)
