"""Shapes & colours (port of Vivia's ShapesView.kt): the prompt names a colour and/or shape; hold the fingertip on
the matching one of four big shapes. Wrong shapes wobble and grey out (no penalty); correct ones pulse and score a
star. OK skips the question."""
import math
import time

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainter, QPainterPath, QPolygonF

from . import ui
from .pointer import Pointer
from .shapes_game import OPTIONS, ShapeOption, ShapeQuestion, ShapesGame
from .strings import tr
from .view import View

DWELL_S, WOBBLE_S, PULSE_S = 0.4, 0.5, 0.6


def star(cx: float, cy: float, ro: float, ri: float) -> QPolygonF:
    return QPolygonF([QPointF(cx + math.cos(-math.pi / 2 + k * math.pi / 5) * (ro if k % 2 == 0 else ri),
                              cy + math.sin(-math.pi / 2 + k * math.pi / 5) * (ro if k % 2 == 0 else ri))
                      for k in range(10)])


class ShapesView(View):
    title_key = "title_shapes"
    hint_key = "hint_shapes"

    def __init__(self, shell):
        super().__init__(shell)
        self.game = ShapesGame()
        self._ptr = Pointer(DWELL_S)
        self._panel = self._area = QRectF()
        self._cells = [QRectF()] * OPTIONS
        self._greyed = [False] * OPTIONS
        self._wobble_at = [0.0] * OPTIONS
        self._pulse_idx, self._pulse_at = -1, 0.0
        self._pulse_opt: ShapeOption | None = None

    def on_size_changed(self, w: float, h: float) -> None:
        f = ui.play_area(w, h)
        self._panel = ui.rect(f.left(), f.top(), f.right(), f.top() + h * 0.15)
        self._area = area = ui.rect(f.left(), self._panel.bottom() + h * 0.02, f.right(), f.bottom())
        gx, gy = area.width() * 0.04, area.height() * 0.05
        cw, ch = (area.width() - 3 * gx) / 2, (area.height() - 3 * gy) / 2
        self._cells = [QRectF(area.left() + gx + (i % 2) * (cw + gx), area.top() + gy + (i // 2) * (ch + gy), cw, ch)
                       for i in range(OPTIONS)]
        self._ptr.radius = min(cw, ch) * 0.3
        self._ptr.clear()
        for i, cell in enumerate(self._cells):
            self._ptr.rect(cell, lambda i=i: self._choose(i))

    def _reset_question(self) -> None:
        self._greyed = [False] * OPTIONS
        self._wobble_at = [0.0] * OPTIONS
        self._ptr.dwell.reset()

    def primary(self) -> None:
        self.game.next()
        self._reset_question()

    def update(self, p, t: float) -> None:
        self._ptr.move(p, self.width, self.height, t)
        self._ptr.hold(t)

    def _choose(self, i: int) -> None:
        if self._greyed[i]:
            return
        now = time.monotonic()
        opt = self.game.question.options[i]
        if self.game.choose(i):
            self.scores.record("shapes", self.game.score)
            self._pulse_idx, self._pulse_opt, self._pulse_at = i, opt, now
            self.synth.play_right()
            self._reset_question()
        else:
            self._greyed[i], self._wobble_at[i] = True, now
            self.synth.play_wrong()

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        if self.width == 0:
            return
        now = time.monotonic()
        ui.panel(p, self._area)
        for i, o in enumerate(self.game.question.options):
            self._draw_option(p, i, o, now)
        self._draw_pulse(p, now)
        self._draw_prompt(p)
        self._ptr.draw_cursor(p, 14)

    def _draw_option(self, p: QPainter, i: int, o: ShapeOption, now: float) -> None:
        cell, greyed, dwell = self._cells[i], self._greyed[i], self._ptr.dwell
        hover = ui.contains(cell, self._ptr.cursor)
        ui.panel(p, cell, "#263238" if hover and not greyed else "#222222")
        wob = now - self._wobble_at[i]
        dx = math.sin(wob * 1000 / 35.0) * cell.width() * 0.03 * (1 - wob / WOBBLE_S) \
            if self._wobble_at[i] and wob < WOBBLE_S else 0.0
        r = min(cell.width(), cell.height()) * 0.36
        c = cell.center()
        self._draw_shape(p, o.shape, c.x() + dx, c.y(), r, "#555555" if greyed else ui.PALETTE[o.colour])
        if hover and not greyed and dwell.holding_on(lambda a: ui.contains(cell, a)):
            rr = r * 1.3
            ui.stroke(p, "#00E676", r * 0.14, round_cap=True)
            ui.arc(p, ui.rect(c.x() - rr, c.y() - rr, c.x() + rr, c.y() + rr), -90, 360 * dwell.progress)

    def _draw_pulse(self, p: QPainter, now: float) -> None:
        """Short grow-and-fade of the shape that was just chosen correctly."""
        o = self._pulse_opt
        if o is None:
            return
        t = (now - self._pulse_at) / PULSE_S
        if t >= 1:
            self._pulse_opt = None
            return
        cell = self._cells[self._pulse_idx]
        r = min(cell.width(), cell.height()) * 0.36
        self._draw_shape(p, o.shape, cell.center().x(), cell.center().y(), r * (1 + 0.5 * t),
                         ui.with_alpha(ui.PALETTE[o.colour], int(255 * (1 - t))))

    @staticmethod
    def _draw_shape(p: QPainter, shape: str, cx: float, cy: float, r: float, color) -> None:
        ui.fill(p, color)
        if shape == "circle":
            p.drawEllipse(QPointF(cx, cy), r, r)
        elif shape == "square":
            p.drawRoundedRect(ui.rect(cx - r * 0.9, cy - r * 0.9, cx + r * 0.9, cy + r * 0.9), r * 0.15, r * 0.15)
        elif shape == "triangle":
            p.drawPolygon(QPolygonF([QPointF(cx, cy - r), QPointF(cx + r * 1.05, cy + r * 0.8),
                                     QPointF(cx - r * 1.05, cy + r * 0.8)]))
        elif shape == "star":
            p.drawPolygon(star(cx, cy, r, r * 0.45))
        else:
            heart = QPainterPath(QPointF(cx, cy + r * 0.95))
            heart.cubicTo(cx - r * 1.5, cy + r * 0.1, cx - r * 0.9, cy - r * 1.0, cx, cy - r * 0.35)
            heart.cubicTo(cx + r * 0.9, cy - r * 1.0, cx + r * 1.5, cy + r * 0.1, cx, cy + r * 0.95)
            p.drawPath(heart)

    def _draw_prompt(self, p: QPainter) -> None:
        panel = self._panel
        ui.panel(p, panel)
        h, cy = panel.height(), panel.center().y()
        # star counter on the right, prompt centred in the remaining width
        star_r, cx = h * 0.2, panel.right() - h * 0.9
        ui.fill(p, "#FFC800")
        p.drawPolygon(star(cx - h * 0.55, cy, star_r, star_r * 0.45))
        best_w, best = 0.0, self.scores.best("shapes")
        if best is not None:
            s = tr("shapes_best", best)
            best_w = ui.text_width(s, h * 0.3, bold=True)
            ui.text_mid(p, s, panel.left() + h * 0.4, cy, h * 0.3, "#9E9E9E", align="left", bold=True)
        ui.text_mid(p, str(self.game.score), cx - h * 0.25, cy, h * 0.4, "#FFC800", align="left", bold=True)
        prompt, size = self._prompt(self.game.question), h * 0.45
        room = panel.width() - h * 1.6 - 2 * (best_w + h * 0.8)   # between the best label and the star counter
        w = ui.text_width(prompt, size, bold=True)
        if w > room > 0:
            size *= room / w                                      # longer languages shrink instead of colliding
        ui.text_mid(p, prompt, panel.left() + (panel.width() - h * 1.6) / 2, cy, size, bold=True)

    @staticmethod
    def _prompt(q: ShapeQuestion) -> str:
        """Quiz prompt in the user's language; word order and grammar live in the strings."""
        colour = tr("colour_names")[q.colour] if q.colour is not None else None
        shape = tr(f"shape_{q.shape}") if q.shape is not None else None
        if shape is not None and colour is not None:
            return tr("shapes_prompt_both", colour, shape)
        return tr("shapes_prompt_colour", colour) if colour is not None else tr("shapes_prompt_shape", shape)
