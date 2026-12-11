"""Connect the dots (port of Vivia's DotsView.kt): touch the highlighted dot with the fingertip, lines join up in
order, and the finished shape is filled with colour. OK or left / right goes to the next picture."""
import math
import time

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainter, QPolygonF

from . import ui
from .dots_game import DotsGame
from .pointer import Pointer
from .strings import tr
from .view import View


class DotsView(View):
    title_key = "title_dots"
    hint_key = "hint_dots"

    def __init__(self, shell):
        super().__init__(shell)
        self.game = DotsGame()
        self._ptr = Pointer(0.4)
        self._panel = self._board = self._next_btn = QRectF()
        self._r = 0.0
        self._done_at = 0.0

    def on_size_changed(self, w: float, h: float) -> None:
        self._r = h * 0.042
        f = ui.play_area(w, h)
        self._panel = panel = ui.rect(f.left(), f.top(), f.right(), f.top() + h * 0.13)
        self._board = ui.rect(f.left(), panel.bottom() + h * 0.02, f.right(), f.bottom())
        self._next_btn = ui.rect(panel.right() - panel.width() * 0.2 - 14, panel.top() + 14, panel.right() - 14,
                                 panel.bottom() - 14)
        self._ptr.radius = h * 0.05
        self._ptr.clear()
        self._ptr.rect(self._next_btn, lambda: self._advance(1))

    def _dot(self, i: int) -> tuple[float, float]:
        """View position of dot `i`: the picture is scaled uniformly (square) and centred inside the board."""
        b = self._board
        side = min(b.width(), b.height()) - 2 * self._r * 1.8
        x, y = self.game.picture.points[i]
        return (b.center().x() - side / 2 + x * side, b.center().y() - side / 2 + y * side)

    def update(self, p, t: float) -> None:
        pt = self._ptr.move(p, self.width, self.height, t)
        self._ptr.hold(t)
        g = self.game
        if pt is not None and self._r > 0 and not g.done:
            n = g.next
            if math.dist(pt, self._dot(n)) <= self._r * 2.0 and g.touch(n):
                self.synth.play(60 + min(n, 14) * 2)
                if g.done:
                    self._done_at = time.monotonic()
                    self.synth.play(84)

    def primary(self) -> None:
        self._advance(1)

    def step(self, delta: int) -> None:
        self._advance(-1 if delta < 0 else 1)

    def _advance(self, d: int) -> None:
        self.game.step(d)
        self._done_at = 0.0

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        if self._r == 0:
            return
        ui.panel(p, self._board)
        self._draw_picture(p, time.monotonic())
        self._draw_header(p)
        self._ptr.draw_cursor(p, 14)

    def _draw_picture(self, p: QPainter, now: float) -> None:
        g, r = self.game, self._r
        dots = [QPointF(*self._dot(i)) for i in range(g.count)]
        if g.done:       # closed outline, filled
            shape = QPolygonF(dots)
            ui.fill(p, ui.with_alpha(g.picture.fill, int(255 * min(max((now - self._done_at) / 0.6, 0.0), 1.0))))
            p.drawPolygon(shape)
            ui.stroke(p, "#FFFFFF", r * 0.3, round_cap=True, round_join=True)
            p.drawPolygon(shape)
        else:
            ui.stroke(p, "#FFC800", r * 0.3, round_cap=True, round_join=True)
            for i in range(1, g.reached):
                p.drawLine(dots[i - 1], dots[i])
        for i, d in enumerate(dots):
            reached, is_next = i < g.reached, i == g.next
            pulse = 1 + 0.12 * math.sin(now / 0.25) if is_next else 1.0
            if is_next:
                ui.fill(p, ui.with_alpha("#00E676", 90))
                p.drawEllipse(d, r * 1.6 * pulse, r * 1.6 * pulse)
            ui.fill(p, "#FFC800" if reached else "#00E676" if is_next else "#E0E0E0")
            p.drawEllipse(d, r * pulse, r * pulse)
            ui.text_mid(p, str(i + 1), d.x(), d.y(), r * 1.1, "#202020", bold=True)

    def _draw_header(self, p: QPainter) -> None:
        panel, g = self._panel, self.game
        ui.panel(p, panel)
        ui.button(p, self._next_btn, tr("dots_next"), self._ptr.cursor, self._ptr.dwell, active=g.done)
        msg = tr("dots_done" if g.done else "dots_connect", tr(g.picture.name))
        ui.text_mid(p, msg, (panel.left() + self._next_btn.left()) / 2, panel.center().y(), panel.height() * 0.5,
                    "#00E676" if g.done else "#FFFFFF", bold=True)
