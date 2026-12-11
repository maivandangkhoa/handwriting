"""Whack-a-mole (port of Vivia's MoleView.kt): a mole pops up in one of 9 holes; touch it with the fingertip.
60-second round, OK (or holding Play again) restarts."""
import math
import time

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainter

from . import ui
from .mole_game import HOLES, MoleGame
from .pointer import Pointer
from .strings import tr
from .view import View


class MoleView(View):
    title_key = "game_mole"
    hint_key = "hint_mole"

    def __init__(self, shell):
        super().__init__(shell)
        self.game = MoleGame()
        self._ptr = Pointer(0.4)
        self._started = self._was_over = self._new_best = False
        self._last_t = 0.0
        self._hit_hole, self._hit_at = -1, 0.0
        self._panel = self._info = self._again = ui.rect(0, 0, 0, 0)
        self._holes = [ui.rect(0, 0, 0, 0)] * HOLES
        self._r = 0.0

    def on_size_changed(self, w: float, h: float) -> None:
        f = ui.play_area(w, h)
        side, left, top = f.height(), f.left(), f.top()
        self._panel = ui.rect(left, top, left + side, top + side)
        inner = ui.inset(self._panel, ui.PANEL_PAD * 2)
        cell = inner.width() / 3
        self._r = r = cell * 0.36
        self._holes = []
        for i in range(HOLES):
            cx, cy = inner.left() + (i % 3 + 0.5) * cell, inner.top() + (i // 3 + 0.5) * cell + r * 0.3
            self._holes.append(ui.rect(cx - cell / 2, cy - cell / 2, cx + cell / 2, cy + cell / 2))
        self._info = ui.rect(left + side + 20, f.top(), f.right(), f.bottom())
        c = self._panel.center()
        self._again = ui.rect(c.x() - side * 0.25, c.y() + h * 0.12, c.x() + side * 0.25, c.y() + h * 0.24)
        self._ptr.radius = side * 0.1
        self._ptr.clear()
        self._ptr.rect(self._again, lambda: self.primary() if self.game.over else None)

    def _hole_at(self, pt) -> int:
        return next((i for i, cell in enumerate(self._holes) if ui.contains(cell, pt)), -1)

    def update(self, p, t: float) -> None:
        if not self._started:
            self._started = True
            self.game.start(t)
        self._last_t = t
        pt = self._ptr.move(p, self.width, self.height, t)
        self.game.tick(t)
        h = self._hole_at(pt) if pt is not None else -1
        if self.game.touch(h):
            self._hit_hole, self._hit_at = h, time.monotonic()
            self.synth.play(72 + self.game.score % 5 * 2)
        if self.game.over and not self._was_over:
            self.synth.play(60)
            self._new_best = self.scores.record("mole", self.game.score)
        self._ptr.hold(t) if self.game.over else self._ptr.cancel()
        self._was_over = self.game.over

    def primary(self) -> None:
        self.game.start(self._last_t)
        self._hit_hole, self._was_over, self._new_best = -1, False, False

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        if self._r == 0:
            return
        ui.panel(p, self._panel, "#3E2A1A")
        for i in range(HOLES):
            self._draw_hole(p, i)
        self._draw_hud(p)
        if self.game.over:
            self._draw_over(p)
        self._ptr.draw_cursor(p, 14)

    def _draw_hole(self, p: QPainter, i: int) -> None:
        cell, r = self._holes[i], self._r
        cx, cy = cell.center().x(), cell.center().y() + r * 0.3
        hole = ui.rect(cx - r, cy - r * 0.38, cx + r, cy + r * 0.38)
        ui.fill(p, "#1A0F08")
        p.drawEllipse(hole)
        k = (time.monotonic() - self._hit_at) / 0.45
        if i == self.game.mole:
            rise = min(self.game.age() * 8, 1.0)
            p.save()
            p.setClipRect(ui.rect(cell.left(), cell.top() - r, cell.right(), cy), Qt.IntersectClip)
            self._draw_mole(p, cx, cy + r * (1 - rise) * 1.6, False)
            p.restore()
        elif i == self._hit_hole and k < 1:
            by = cy - r * 0.2 - r * 0.4 * k
            self._draw_mole(p, cx, by, True)
            ui.stroke(p, "#FFEB3B", r * 0.08, round_cap=True)
            for s in range(8):
                a, d0 = s * math.pi / 4, r * (1.1 + k * 0.5)
                d1, oy = d0 + r * 0.25, by - r
                p.drawLine(QPointF(cx + d0 * math.cos(a), oy + d0 * math.sin(a)),
                           QPointF(cx + d1 * math.cos(a), oy + d1 * math.sin(a)))
        ui.fill(p, "#5D4030")      # front lip of the hole
        ui.arc(p, ui.rect(hole.left() - r * 0.08, hole.top(), hole.right() + r * 0.08, hole.bottom() + r * 0.1), 0, 180)
        if ui.contains(cell, self._ptr.cursor):
            ui.stroke(p, "#80DEEA", 4)
            p.drawEllipse(hole)

    def _draw_mole(self, p: QPainter, cx: float, base: float, dizzy: bool) -> None:
        """Body bottom near (cx, base); the mole is about 1.9r tall."""
        r = self._r
        ui.fill(p, "#8D6E63")
        p.drawEllipse(ui.rect(cx - r * 0.85, base - r * 1.9, cx + r * 0.85, base + r * 0.6))
        ui.fill(p, "#6D4C41")
        for sx in (-1, 1):
            p.drawEllipse(QPointF(cx + sx * r * 0.7, base - r * 1.7), r * 0.22, r * 0.22)
        ey = base - r * 1.15
        for sx in (-1, 1):
            x = cx + sx * r * 0.32
            if dizzy:
                ui.stroke(p, "#000000", r * 0.07, round_cap=True)
                p.drawLine(QPointF(x - r * 0.1, ey - r * 0.1), QPointF(x + r * 0.1, ey + r * 0.1))
                p.drawLine(QPointF(x - r * 0.1, ey + r * 0.1), QPointF(x + r * 0.1, ey - r * 0.1))
            else:
                ui.fill(p, "#FFFFFF")
                p.drawEllipse(QPointF(x, ey), r * 0.16, r * 0.16)
                ui.fill(p, "#000000")
                p.drawEllipse(QPointF(x, ey), r * 0.08, r * 0.08)
        ui.fill(p, "#D7A98C")
        p.drawEllipse(ui.rect(cx - r * 0.42, base - r * 0.95, cx + r * 0.42, base - r * 0.35))
        ui.fill(p, "#F06292")
        p.drawEllipse(QPointF(cx, base - r * 0.8), r * 0.14, r * 0.14)
        ui.stroke(p, "#4E342E", r * 0.04, round_cap=True)
        for sx in (-1, 1):
            p.drawLine(QPointF(cx + sx * r * 0.5, base - r * 0.7), QPointF(cx + sx * r * 0.85, base - r * 0.75))

    def _draw_hud(self, p: QPainter) -> None:
        x, h, left = self._info.center().x(), self.height, self.game.time_left()
        ui.text(p, tr("mole_score"), x, h * 0.25, h * 0.06)
        ui.text(p, str(self.game.score), x, h * 0.4, h * 0.14, "#FFC800")
        ui.text(p, tr("mole_time"), x, h * 0.6, h * 0.06)
        ui.text(p, str(math.ceil(left)), x, h * 0.74, h * 0.12, "#FF5252" if left <= 10 else "#80DEEA")

    def _draw_over(self, p: QPainter) -> None:
        c, h = self._panel.center(), self.height
        ui.fill(p, ui.with_alpha("#000000", 190))
        p.drawRoundedRect(self._panel, 24, 24)
        ui.text(p, tr("mole_time_up"), c.x(), c.y() - h * 0.2, h * 0.1)
        ui.text(p, tr("score_label", self.game.score), c.x(), c.y() - h * 0.05, h * 0.13, "#FFC800")
        best = self.scores.best("mole") or 0
        ui.text(p, tr("mole_new_best") if self._new_best else tr("mole_best", best), c.x(), c.y() + h * 0.05, h * 0.05)
        ui.button(p, self._again, tr("mole_play_again"), self._ptr.cursor, self._ptr.dwell)
