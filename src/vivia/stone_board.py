"""What Vivia's Gomoku and Go screens share: a wooden grid board with stones on the intersections, a ghost stone
under the fingertip, the hold arc, a side panel, and the computer playing its sides after a short visible pause.
Subclasses give the game, the sizes that differ, the buttons and the panel."""
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainter

from . import ui
from .pointer import Pointer
from .view import View

MOVE_S = 0.7
DWELL_S = 0.33
BOARD_HOLD_S = 0.5      # longer than Vivia's 0.33 s on the board: a finger pointing from afar jitters across points
AUTO_LABELS = ("auto_off", "auto_plays_black", "auto_plays_white", "auto_plays_both")
WOOD, INK, RIM = QColor("#DEB85F"), QColor("#5D4037"), QColor("#606060")


class StoneBoardView(View):
    # all as fractions of a cell
    POINTER_RADIUS = 0.45
    LINE, STAR = 0.04, 0.1
    STONE, STONE_RIM = 0.43, 0.03
    LAST_LINE, LAST_RADIUS = 0.07, 0.18
    ARC = 0.08

    def __init__(self, shell, game):
        super().__init__(shell)
        self.game = game
        self._ptr = Pointer(DWELL_S)
        self._size = self._ox = self._oy = self._cell = 0.0
        self._side_panel = ui.rect(0, 0, 0, 0)
        self._auto = 0                  # sides the computer plays: bit 0 = Black (first), bit 1 = White
        self._generation = 0
        self._move_at = None            # (generation, time) of the computer's pending move
        self._now = 0.0

    # ---- for subclasses ----
    def _layout_buttons(self, left: float, right: float, button_h: float) -> None:
        """Place the buttons between `left` and `right` and register them with the pointer."""
        raise NotImplementedError

    def _stars(self) -> tuple:
        raise NotImplementedError

    def _finished(self) -> bool:
        raise NotImplementedError

    def _human_move(self, r: int, c: int) -> None:
        raise NotImplementedError

    def _computer_move(self) -> None:
        raise NotImplementedError

    def _draw_panel(self, p: QPainter) -> None:
        raise NotImplementedError

    # ---- layout / input ----
    def on_size_changed(self, w: float, h: float) -> None:
        f = ui.play_area(w, h)
        self._size = f.height()
        self._cell = cell = self._size / self.game.n
        self._ox, self._oy = f.left(), f.top()
        self._ptr.radius = cell * self.POINTER_RADIUS
        left = self._ox + self._size + cell * 0.5
        self._side_panel = ui.rect(left, self._oy, f.right(), self._oy + self._size)
        self._ptr.clear()
        self._layout_buttons(left + cell * 0.3, self._side_panel.right() - cell * 0.3, self._size * 0.1)
        self._ptr.area(lambda p: True, self._tap)

    def _tap(self, p) -> None:
        at = self._nearest(p)
        if at is not None:
            self._human_move(*at)

    def primary(self) -> None:
        self._generation += 1
        self._move_at = None
        self.game.reset()
        self._ptr.dwell.reset()
        self._maybe_auto_move()

    def step(self, delta: int) -> None:
        self._auto = (self._auto + 1) % 4
        self._ptr.dwell.reset()
        self._maybe_auto_move()

    def _maybe_auto_move(self) -> None:
        """If the side to move is computer-controlled, play its move after a short pause so it is visible."""
        if self._move_at is not None:
            gen, at = self._move_at
            if self._now < at:
                return
            self._move_at = None
            if gen == self._generation and not self._finished():
                self._computer_move()
        if not self._finished() and self._auto & (1 << (self.game.turn - 1)):
            self._move_at = (self._generation, self._now + MOVE_S)

    def update(self, p, t: float) -> None:
        if t > 0:           # t = 0 is the shell saying "no hand", not a time
            self._now = t
        self._maybe_auto_move()
        cursor = self._ptr.move(p, self.width, self.height, t)
        on_board = cursor is not None and self._nearest(cursor) is not None
        self._ptr.dwell.hold_s = BOARD_HOLD_S if on_board else DWELL_S
        self._ptr.hold(t)

    def _px(self, i: int) -> float:
        return self._ox + self._cell * (i + 0.5)

    def _py(self, i: int) -> float:
        return self._oy + self._cell * (i + 0.5)

    def _nearest(self, p) -> tuple[int, int] | None:
        c, r = int((p[0] - self._ox) // self._cell), int((p[1] - self._oy) // self._cell)
        return (r, c) if 0 <= r < self.game.n and 0 <= c < self.game.n else None

    # ---- painting ----
    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        g, n, cell = self.game, self.game.n, self._cell
        if self._size == 0:
            return
        ui.fill(p, WOOD)
        p.drawRoundedRect(ui.rect(self._ox, self._oy, self._ox + self._size, self._oy + self._size), cell * 0.3, cell * 0.3)
        ui.stroke(p, INK, cell * self.LINE)
        for i in range(n):
            p.drawLine(QPointF(self._px(0), self._py(i)), QPointF(self._px(n - 1), self._py(i)))
            p.drawLine(QPointF(self._px(i), self._py(0)), QPointF(self._px(i), self._py(n - 1)))
        ui.fill(p, INK)
        for r in self._stars():
            for c in self._stars():
                p.drawEllipse(QPointF(self._px(c), self._py(r)), cell * self.STAR, cell * self.STAR)
        for i, who in enumerate(g.board):
            if who:
                self._stone(p, self._px(i % n), self._py(i // n), who, 1.0)
        if g.last >= 0:
            ui.stroke(p, "#E53935", cell * self.LAST_LINE)
            p.drawEllipse(QPointF(self._px(g.last % n), self._py(g.last // n)), cell * self.LAST_RADIUS, cell * self.LAST_RADIUS)
        cursor, dwell = self._ptr.cursor, self._ptr.dwell
        if cursor is not None:
            at = None if self._finished() else self._nearest(cursor)
            if at is not None and g.stone_at(*at) == 0:
                self._stone(p, self._px(at[1]), self._py(at[0]), g.turn, 0.45)
            if dwell.progress > 0 and dwell.anchor is not None:
                a = dwell.anchor
                ui.stroke(p, "#00E676", cell * self.ARC)
                ui.arc(p, ui.rect(a[0] - cell * 0.5, a[1] - cell * 0.5, a[0] + cell * 0.5, a[1] + cell * 0.5),
                       -90, 360 * dwell.progress)
            self._ptr.draw_cursor(p)
        ui.panel(p, self._side_panel)
        self._draw_panel(p)

    def _stone(self, p: QPainter, x: float, y: float, who: int, alpha: float) -> None:
        a, r = int(255 * alpha), self._cell * self.STONE
        ui.fill(p, ui.with_alpha("#000000" if who == 1 else "#FFFFFF", a))
        p.drawEllipse(QPointF(x, y), r, r)
        ui.stroke(p, ui.with_alpha(RIM, a), self._cell * self.STONE_RIM)
        p.drawEllipse(QPointF(x, y), r, r)
