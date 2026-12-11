"""Memory match (port of Vivia's MemoryView.kt): 12 face-down cards (6 pairs). Hold the fingertip on a card to flip
it; find all the pairs."""
import math

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainter, QPainterPath, QPolygonF

from . import ui
from .memory_game import Flip, MemoryGame
from .pointer import Pointer
from .strings import tr
from .view import View

PAIRS, COLS, ROWS = 6, 4, 3
DWELL_S, MISMATCH_S = 0.4, 1.2
FLIP_NOTE = 72
MATCH_NOTES = (72, 74, 76, 79, 81, 84)
SMALL = "#212121"       # eyes, nose: parts narrower than 14 of the 100-unit box
# Icons 0..2 = Vivia's cat, fish and duck (Animals.kt), as parts in a 0..100 box: ("o", cx, cy, rx, ry) or
# ("p", x, y, ...); each animal's tints cycle over its parts.
ANIMALS = (
    ((("o", 50, 84, 26, 14), ("p", 24, 40, 28, 12, 46, 30), ("p", 76, 40, 72, 12, 54, 30), ("o", 50, 54, 30, 26),
      ("o", 39, 50, 6, 6), ("o", 61, 50, 6, 6), ("p", 45, 60, 55, 60, 50, 67)), ("#FB8C00",)),
    ((("p", 40, 34, 56, 12, 64, 36), ("p", 44, 66, 56, 88, 62, 64), ("p", 70, 50, 96, 28, 96, 72),
      ("o", 44, 50, 33, 21), ("o", 40, 56, 18, 8), ("o", 28, 44, 5, 5)), ("#1E88E5", "#40C4FF")),
    ((("o", 44, 68, 34, 22), ("o", 38, 66, 17, 11), ("o", 68, 32, 17, 17), ("p", 82, 28, 98, 34, 82, 42),
      ("o", 72, 27, 3.5, 3.5)), ("#FDD835", "#FBC02D", "#FDD835", "#FB8C00")),
)


def _polygon(xy) -> QPolygonF:
    return QPolygonF([QPointF(xy[i], xy[i + 1]) for i in range(0, len(xy), 2)])


class MemoryView(View):
    title_key = "game_memory"
    hint_key = "hint_memory"

    def __init__(self, shell):
        super().__init__(shell)
        self.game = MemoryGame(PAIRS)
        self._ptr = Pointer(DWELL_S)
        self._mismatch_at = self._now = 0.0
        self._panel = self._new_btn = QRectF()
        self._cards = [QRectF()] * (PAIRS * 2)
        self._info_y = 0.0

    def on_size_changed(self, w: float, h: float) -> None:
        f = ui.play_area(w, h)
        header_h = h * 0.1
        self._panel = panel = ui.rect(f.left(), f.top() + header_h + h * 0.02, f.right(), f.bottom())
        inner = ui.inset(panel, ui.PANEL_PAD * 2)
        gap = h * 0.025
        ch = (inner.height() - gap * (ROWS - 1)) / ROWS
        cw = min(ch * 1.1, (inner.width() - gap * (COLS - 1)) / COLS)
        x0, y0 = inner.center().x() - (cw * COLS + gap * (COLS - 1)) / 2, inner.top()
        self._cards = [QRectF(x0 + (i % COLS) * (cw + gap), y0 + (i // COLS) * (ch + gap), cw, ch)
                       for i in range(PAIRS * 2)]
        self._new_btn = ui.rect(panel.right() - h * 0.3, f.top(), panel.right(), f.top() + header_h)
        self._info_y = f.top() + header_h / 2
        self._ptr.radius = min(cw, ch) * 0.35
        self._ptr.clear()
        self._ptr.rect(self._new_btn, self.primary)
        for i, card in enumerate(self._cards):
            self._ptr.rect(card, lambda i=i: self._flip(i))

    def primary(self) -> None:
        self.game.reset()
        self._ptr.dwell.reset()

    def update(self, p, t: float) -> None:
        self._ptr.move(p, self.width, self.height, t)
        if self.game.mismatch_pending and t - self._mismatch_at >= MISMATCH_S:
            self.game.resolve_mismatch()
        self._now = t
        self._ptr.hold(t)

    def _flip(self, i: int) -> None:
        result = self.game.flip(i)
        if result is Flip.MATCH:
            self.synth.play(MATCH_NOTES[self.game.deck[i]])
            if self.game.won:
                self.scores.record("memory", self.game.moves, lower_is_better=True)
        elif result is Flip.MISMATCH:
            self._mismatch_at = self._now
        elif result is Flip.FIRST:
            self.synth.play(FLIP_NOTE)

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        if self._panel.isEmpty():
            return
        g, best = self.game, self.scores.best("memory")
        info = tr("memory_win", g.moves) if g.won else \
            tr("memory_moves", g.moves) + ("   " + tr("best_paren", best) if best is not None else "")
        ui.text_mid(p, info, self._panel.left(), self._info_y, self.height * 0.06, align="left")
        ui.button(p, self._new_btn, tr("new_game"), self._ptr.cursor, self._ptr.dwell)
        ui.panel(p, self._panel)
        for i in range(len(self._cards)):
            self._draw_card(p, i)
        self._ptr.draw_cursor(p, 14)

    def _draw_card(self, p: QPainter, i: int) -> None:
        r, g, dwell = self._cards[i], self.game, self._ptr.dwell
        rad = r.width() * 0.12
        up, hover = g.is_face_up(i), ui.contains(r, self._ptr.cursor)
        ui.fill(p, "#C8E6C9" if g.is_matched(i) else "#FFFFFF" if up else "#37474F" if hover else "#2A2A2A")
        p.drawRoundedRect(r, rad, rad)
        if up:
            self._draw_icon(p, g.deck[i], r)
        else:
            ui.text_mid(p, "?", r.center().x(), r.center().y(), r.height() * 0.5, "#5A5A5A")
        if hover and not up and not g.mismatch_pending and dwell.holding_on(lambda a: ui.contains(r, a)):
            ui.fill(p, ui.with_alpha("#00E676", 170))
            bar = ui.rect(r.left(), r.bottom() - 10, r.left() + r.width() * dwell.progress, r.bottom())
            p.drawRoundedRect(bar, 5, 5)

    def _draw_icon(self, p: QPainter, icon: int, r: QRectF) -> None:
        """Icons 0..5 = cat, fish, duck and star, heart, sun, drawn in a 0..100 box inside the card."""
        s = min(r.width(), r.height()) * 0.8 / 100
        p.save()
        p.translate(r.center().x() - 50 * s, r.center().y() - 50 * s)
        p.scale(s, s)
        if icon < 3:
            parts, tints = ANIMALS[icon]
            for k, part in enumerate(parts):
                if part[0] == "o":
                    _, cx, cy, rx, ry = part
                    ui.fill(p, SMALL if 2 * rx < 14 else tints[k % len(tints)])
                    p.drawEllipse(QPointF(cx, cy), rx, ry)
                else:
                    xs = part[1::2]
                    ui.fill(p, SMALL if max(xs) - min(xs) < 14 else tints[k % len(tints)])
                    p.drawPolygon(_polygon(part[1:]))
        elif icon == 3:
            ui.fill(p, "#FDD835")
            p.drawPolygon(QPolygonF([QPointF(50 + (46 if k % 2 == 0 else 20) * math.cos(math.radians(-90 + k * 36)),
                                             54 + (46 if k % 2 == 0 else 20) * math.sin(math.radians(-90 + k * 36)))
                                     for k in range(10)]))
        elif icon == 4:
            heart = QPainterPath(QPointF(50, 88))
            heart.cubicTo(4, 56, 8, 14, 32, 14)
            heart.cubicTo(42, 14, 48, 22, 50, 30)
            heart.cubicTo(52, 22, 58, 14, 68, 14)
            heart.cubicTo(92, 14, 96, 56, 50, 88)
            ui.fill(p, "#E53935")
            p.drawPath(heart)
        else:
            ui.fill(p, "#FB8C00")
            for k in range(8):
                p.save()
                p.translate(50, 50)
                p.rotate(k * 45)
                p.translate(-50, -50)
                p.drawPolygon(_polygon((43, 28, 57, 28, 50, 4)))
                p.restore()
            ui.fill(p, "#FDD835")
            p.drawEllipse(QPointF(50, 50), 24, 24)
        p.restore()
