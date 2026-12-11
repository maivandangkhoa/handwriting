"""Air drawing (port of Vivia's DrawView.kt): strokes in a framed area, a cursor that follows the finger, and the
colour palette as a panel of its own down the right side (hold on a colour to pick it)."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath

from . import ui
from .pointer import Pointer
from .view import View

DWELL_S = 0.2


class DrawView(View):
    title_key = "game_draw"

    def __init__(self, shell):
        super().__init__(shell)
        self.palette = ui.PALETTE
        self._color = len(self.palette) - 1          # white
        self._strokes: list[tuple[QColor, QPainterPath]] = []
        self._current: QPainterPath | None = None
        self._ptr = Pointer(DWELL_S)
        self._pen_down = False
        self._panel = self._area = ui.rect(0, 0, 0, 0)
        self._swatches: list = []

    @property
    def color_index(self) -> int:
        return self._color

    @color_index.setter
    def color_index(self, v: int) -> None:
        self._color = v % len(self.palette)

    def on_size_changed(self, w: float, h: float) -> None:
        f = ui.play_area(w, h)
        self._panel = ui.rect(w * 0.79, f.top(), f.right(), f.bottom())
        self._area = ui.rect(f.left(), f.top(), self._panel.left() - w * 0.015, f.bottom())
        self._swatches = ui.swatch_grid(ui.inset(self._panel, ui.PANEL_PAD), len(self.palette))
        self._ptr.radius = self._swatches[0][1]
        self._ptr.clear()
        for i, (c, r) in enumerate(self._swatches):
            self._ptr.circle(c, r, lambda i=i: setattr(self, "color_index", i))

    def update_pen(self, p, down: bool, t: float) -> None:
        """`p` normalised (0..1) position, None when the hand is lost; `down` = the pen is down."""
        pt = self._ptr.move(p, self.width, self.height, t)
        if pt is None:
            self._current, self._pen_down = None, False
            self._ptr.cancel()
            return
        on_palette = ui.contains(self._panel, pt)          # the pen is up over the panel
        self._ptr.hold(t) if on_palette else self._ptr.cancel()
        self._pen_down = down and not on_palette and ui.contains(self._area, pt)
        if not self._pen_down:
            self._current = None
        elif self._current is None:
            self._current = QPainterPath(QPointF(*pt))
            self._strokes.append((self.palette[self._color], self._current))
        else:
            self._current.lineTo(QPointF(*pt))

    def update(self, p, t: float) -> None:
        self.update_pen(p, False, t)

    def clear(self) -> None:
        self._strokes.clear()
        self._current = None

    def primary(self) -> None:
        self.clear()

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        ui.panel(p, self._area, "#161616")
        ui.panel(p, self._panel)
        p.save()
        p.setClipRect(self._area, Qt.IntersectClip)
        for color, path in self._strokes:
            ui.stroke(p, color, 10, round_cap=True, round_join=True)
            if path.elementCount() == 1:
                p.drawPoint(path.elementAt(0).x, path.elementAt(0).y)
            p.drawPath(path)
        p.restore()
        cursor, dwell = self._ptr.cursor, self._ptr.dwell
        for i, (c, r) in enumerate(self._swatches):
            ui.swatch(p, c, r, self.palette[i], i == self._color, cursor, dwell)
        if cursor is not None and not ui.contains(self._panel, cursor):   # over the palette the swatch ring is the feedback
            ui.fill(p, "#00E676" if self._pen_down else "#FF5252")
            p.drawEllipse(QPointF(*cursor), 14, 14)
            ui.stroke(p, self.palette[self._color], 4)
            p.drawEllipse(QPointF(*cursor), 26, 26)
