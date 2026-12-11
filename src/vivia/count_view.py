"""Counting (port of Vivia's CountView.kt): count the apples / stars / ducks and hold the fingertip on the button
with the right number."""
import math
import time

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainter, QPolygonF

from . import ui
from .count_game import COLS, OPTIONS, ROWS, CountGame
from .pointer import Pointer
from .strings import tr
from .view import View

DWELL_S, FLASH_S = 0.4, 1.1


def star(cx: float, cy: float, r: float) -> QPolygonF:
    return QPolygonF([QPointF(cx + (r if k % 2 == 0 else r * 0.45) * math.cos(math.radians(-90 + k * 36)),
                              cy + (r if k % 2 == 0 else r * 0.45) * math.sin(math.radians(-90 + k * 36)) + r * 0.08)
                      for k in range(10)])


class CountView(View):
    title_key = "game_count"
    hint_key = "hint_count"

    def __init__(self, shell):
        super().__init__(shell)
        self.game = CountGame()
        self._ptr = Pointer(DWELL_S)
        self._flash_at = 0.0
        self._top = self._area = self._side = QRectF()
        self._buttons = [QRectF()] * OPTIONS
        self._obj_r = 0.0

    def on_size_changed(self, w: float, h: float) -> None:
        f = ui.play_area(w, h)
        col_gap = w * 0.02
        self._top = ui.rect(f.left(), f.top(), f.right(), f.top() + h * 0.13)
        below, split = self._top.bottom() + h * 0.02, f.left() + (f.width() - col_gap) * 0.65
        self._area = ui.rect(f.left(), below, split, f.bottom())
        self._side = side = ui.rect(split + col_gap, below, f.right(), f.bottom())
        pad, gap = ui.PANEL_PAD * 2, h * 0.03
        bh = (side.height() - pad * 2 - gap * 2) / 3
        self._buttons = [ui.rect(side.left() + pad, side.top() + pad + i * (bh + gap), side.right() - pad,
                                 side.top() + pad + i * (bh + gap) + bh) for i in range(OPTIONS)]
        self._obj_r = min(self._area.width() / COLS, self._area.height() / ROWS) * 0.36
        self._ptr.radius = bh * 0.3
        self._ptr.clear()
        for i, r in enumerate(self._buttons):
            self._ptr.rect(r, lambda i=i: self._choose(i))

    def _flashing(self, now: float) -> bool:
        return self._flash_at != 0 and now - self._flash_at < FLASH_S

    def _new_question(self) -> None:
        self.game.next()
        self._flash_at = 0.0
        self._ptr.dwell.reset()

    def primary(self) -> None:
        self._new_question()

    def update(self, p, t: float) -> None:
        self._ptr.move(p, self.width, self.height, t)
        if self._flash_at != 0 and not self._flashing(time.monotonic()):
            self._new_question()
        self._ptr.hold(t)

    def _choose(self, i: int) -> None:
        now = time.monotonic()
        if self._flashing(now):
            return
        was_wrong = self.game.is_wrong(i)
        if self.game.answer(i):
            self._flash_at = now
            self.synth.play_right()
            self.scores.record("count", self.game.score)
        elif not was_wrong:
            self.synth.play_wrong()

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        area, g, dwell = self._area, self.game, self._ptr.dwell
        if area.isEmpty():
            return
        flash = self._flashing(time.monotonic())
        self._draw_top(p, flash)
        ui.panel(p, area, "#1B3A1F" if flash else "#1C1C1C")
        ix, iy = area.width() - 2 * ui.PANEL_PAD, area.height() - 2 * ui.PANEL_PAD
        for x, y in zip(g.xs, g.ys):
            self._draw_object(p, g.kind, area.left() + ui.PANEL_PAD + x * ix, area.top() + ui.PANEL_PAD + y * iy,
                              self._obj_r)
        ui.panel(p, self._side)
        correct = g.options.index(g.count)
        for i, r in enumerate(self._buttons):
            label = str(g.options[i])
            if flash:
                ui.button(p, r, label, None, dwell, active=i == correct, holdable=False, text_scale=0.6)
            elif g.is_wrong(i):
                ui.button(p, r, label, None, dwell, holdable=False, text_scale=0.6)
                ui.fill(p, ui.with_alpha("#101010", 170))
                p.drawRoundedRect(r, r.height() / 4, r.height() / 4)
            else:
                ui.button(p, r, label, self._ptr.cursor, dwell, text_scale=0.6)
        self._ptr.draw_cursor(p, 14)

    def _draw_top(self, p: QPainter, flash: bool) -> None:
        top, g = self._top, self.game
        ui.panel(p, top, "#1B5E20" if flash else "#1C1C1C")
        cy = top.center().y()
        key = "count_well_done" if flash else "count_try_again" if any(g.is_wrong(i) for i in range(OPTIONS)) \
            else "count_how_many"
        ui.text_mid(p, tr(key), top.center().x(), cy, top.height() * 0.5, bold=True)
        sr, sx = top.height() * 0.3, top.left() + top.height() * 0.6      # star counter: gold star + "+N"
        ui.fill(p, "#FFC800")
        p.drawPolygon(star(sx, cy, sr))
        best = self.scores.best("count")
        ui.text_mid(p, f"+{g.score}" + ("   " + tr("best_plain", best) if best is not None else ""), sx + sr * 1.4, cy,
                    top.height() * 0.45, "#FFC800", align="left", bold=True)

    def _draw_object(self, p: QPainter, kind: int, cx: float, cy: float, r: float) -> None:
        if kind == 0:        # apple
            ui.fill(p, "#E53935")
            for sx in (-1, 1):
                p.drawEllipse(QPointF(cx + sx * r * 0.25, cy + r * 0.1), r * 0.8, r * 0.8)
            ui.fill(p, "#6D4C41")
            p.drawRect(ui.rect(cx - r * 0.06, cy - r * 0.95, cx + r * 0.06, cy - r * 0.45))
            ui.fill(p, "#43A047")
            p.drawPolygon(QPolygonF([QPointF(cx + r * 0.06, cy - r * 0.7), QPointF(cx + r * 0.6, cy - r * 0.95),
                                     QPointF(cx + r * 0.4, cy - r * 0.5)]))
        elif kind == 1:
            ui.fill(p, "#FDD835")
            p.drawPolygon(star(cx, cy, r))
        else:                # duck
            ui.fill(p, "#FDD835")
            p.drawEllipse(ui.rect(cx - r * 0.9, cy - r * 0.1, cx + r * 0.6, cy + r * 0.8))
            p.drawEllipse(QPointF(cx + r * 0.35, cy - r * 0.45), r * 0.42, r * 0.42)
            ui.fill(p, "#FB8C00")
            p.drawPolygon(QPolygonF([QPointF(cx + r * 0.72, cy - r * 0.55), QPointF(cx + r * 1.1, cy - r * 0.4),
                                     QPointF(cx + r * 0.72, cy - r * 0.3)]))
            ui.fill(p, "#FBC02D")
            p.drawEllipse(ui.rect(cx - r * 0.7, cy + r * 0.05, cx + r * 0.1, cy + r * 0.5))
            ui.fill(p, "#212121")
            p.drawEllipse(QPointF(cx + r * 0.42, cy - r * 0.52), r * 0.07, r * 0.07)
