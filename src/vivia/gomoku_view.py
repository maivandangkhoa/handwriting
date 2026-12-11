"""Gomoku for two players taking turns (port of Vivia's GomokuView.kt): hold the fingertip over an intersection to
place the stone; Auto lets the computer play Black, White or both."""
from PySide6.QtGui import QPainter

from . import gomoku_ai, ui
from .gomoku_game import DRAW, GomokuGame
from .stone_board import AUTO_LABELS, StoneBoardView
from .strings import tr


class GomokuView(StoneBoardView):
    title_key = "game_gomoku"
    hint_key = "hint_gomoku"

    def __init__(self, shell):
        super().__init__(shell, GomokuGame())
        self._auto_btn = self._new_btn = ui.rect(0, 0, 0, 0)

    def _layout_buttons(self, left: float, right: float, button_h: float) -> None:
        top = lambda k: self._oy + self._size * k
        self._auto_btn = ui.rect(left, top(0.40), right, top(0.40) + button_h)
        self._new_btn = ui.rect(left, top(0.54), right, top(0.54) + button_h)
        self._ptr.rect(self._new_btn, self.primary)
        self._ptr.rect(self._auto_btn, lambda: self.step(1))

    def _stars(self) -> tuple:
        return (3, 7, 11)

    def _finished(self) -> bool:
        return self.game.winner != 0

    def _human_move(self, r: int, c: int) -> None:
        self.game.place(r, c)

    def _computer_move(self) -> None:
        i = gomoku_ai.best(self.game)
        if i >= 0:
            self.game.place(i // self.game.n, i % self.game.n)

    def _draw_panel(self, p: QPainter) -> None:
        g, cursor, dwell = self.game, self._ptr.cursor, self._ptr.dwell
        status = {1: "black_wins", 2: "white_wins", DRAW: "draw"}.get(
            g.winner, "black_to_move" if g.turn == 1 else "white_to_move")
        ui.text(p, tr(status), self._auto_btn.left(), self._oy + self._size * 0.08, self._size * 0.05, align="left")
        ui.button(p, self._auto_btn, tr(AUTO_LABELS[self._auto]), cursor, dwell, active=self._auto != 0)
        ui.button(p, self._new_btn, tr("new_game"), cursor, dwell)
