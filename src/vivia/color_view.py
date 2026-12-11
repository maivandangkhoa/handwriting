"""Animal colouring (port of Vivia's ColorView.kt). Fingertip only: hold still on a colour to pick it (or on
Next / Clear), sweep to draw crayon strokes inside the animal."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QTransform

from . import animals, ui
from .pointer import Pointer
from .strings import tr
from .view import View

DWELL_S = 0.2
DWELL_RADIUS = 0.05


class ColorView(View):
    title_key = "game_color"
    hint_key = "hint_color"

    def __init__(self, shell):
        super().__init__(shell)
        self._animal_index = 0
        self._color = 0
        self._strokes: QImage | None = None           # the crayon layer, view-sized
        self._paths: list[QPainterPath] = []
        self._regions: list[QPainterPath] = []        # per part: its visible area (minus the parts drawn above it)
        self._size = self._ox = self._oy = 0.0
        self._swatches: list = []
        self._next = self._clear_btn = self._palette = ui.rect(0, 0, 0, 0)
        self._ptr = Pointer(DWELL_S)

    @property
    def animal(self) -> animals.Animal:
        return animals.ALL[self._animal_index]

    def on_size_changed(self, w: float, h: float) -> None:
        f = ui.play_area(w, h)
        self._size, self._ox, self._oy = f.height(), f.left(), f.top()
        self._ptr.radius = DWELL_RADIUS * self._size
        self._layout_palette(f)
        self._build_shapes()
        self._strokes = QImage(int(w), int(h), QImage.Format_ARGB32_Premultiplied)
        self._strokes.fill(Qt.transparent)

    def _layout_palette(self, f) -> None:
        size, ox, oy = self._size, self._ox, self._oy
        self._palette = ui.rect(ox + size + size * 0.06, oy, f.right(), oy + size)
        inner = ui.inset(self._palette, ui.PANEL_PAD)
        bh = size * 0.09
        self._clear_btn = ui.rect(inner.left(), inner.bottom() - bh, inner.right(), inner.bottom())
        top = self._clear_btn.top()
        self._next = ui.rect(inner.left(), top - bh - ui.PANEL_PAD, inner.right(), top - ui.PANEL_PAD)
        self._swatches = ui.swatch_grid(ui.rect(inner.left(), inner.top(), inner.right(), self._next.top() - ui.PANEL_PAD),
                                        len(ui.PALETTE))
        self._ptr.clear()
        for i, (c, r) in enumerate(self._swatches):
            self._ptr.circle(c, r, lambda i=i: setattr(self, "_color", i))
        self._ptr.rect(self._next, lambda: self.step(1))
        self._ptr.rect(self._clear_btn, self.clear)

    def _build_shapes(self) -> None:
        m = QTransform().translate(self._ox, self._oy).scale(self._size / 100, self._size / 100)
        self._paths = [m.map(part) for part in self.animal.parts]
        self._regions = []
        for i, path in enumerate(self._paths):
            visible = QPainterPath(path)
            for above in self._paths[i + 1:]:
                visible = visible.subtracted(above)
            self._regions.append(visible)

    def step(self, delta: int) -> None:
        self._animal_index = (self._animal_index + delta) % len(animals.ALL)
        self.clear()
        self._build_shapes()

    def primary(self) -> None:
        self.clear()

    def clear(self) -> None:
        if self._strokes is not None:
            self._strokes.fill(Qt.transparent)
        self._ptr.dwell.reset()

    def update(self, p, t: float) -> None:
        prev = self._ptr.cursor
        pt = self._ptr.move(p, self.width, self.height, t)
        if pt is None:
            self._ptr.cancel()
            return
        self._ptr.hold(t)
        self._paint_along(prev or pt, pt)

    def _paint_along(self, a, b) -> None:
        """Sweeping the fingertip draws a crayon stroke between two samples. Each end paints only inside the part it
        sits in (clipped to that part's visible area), so colour never crosses an outline into a neighbouring part."""
        if self._strokes is None:
            return
        regions = []
        for end in (a, b):
            r = self._region_at(end)
            if r is not None and all(r is not seen for seen in regions):
                regions.append(r)
        if not regions:
            return
        painter = QPainter(self._strokes)
        painter.setRenderHint(QPainter.Antialiasing)
        ui.stroke(painter, ui.PALETTE[self._color], self._size * 0.05, round_cap=True, round_join=True)
        for region in regions:
            painter.setClipPath(region)
            if a == b:
                painter.drawPoint(QPointF(*a))
            else:
                painter.drawLine(QPointF(*a), QPointF(*b))
        painter.end()

    def _region_at(self, pt) -> QPainterPath | None:
        """Visible area of the topmost part under `pt`, or None if it is on no part."""
        return next((r for r in reversed(self._regions) if r.contains(QPointF(*pt))), None)

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        size, ox, oy = self._size, self._ox, self._oy
        if size == 0:
            return
        ui.fill(p, "#FFFFFF")
        p.drawRoundedRect(ui.rect(ox, oy, ox + size, oy + size), size * 0.03, size * 0.03)
        if self._strokes is not None:
            p.drawImage(QPointF(0, 0), self._strokes)
        ui.stroke(p, "#202020", size * 0.012, round_join=True)
        for path in self._paths:
            p.drawPath(path)
        ui.panel(p, self._palette)
        cursor, dwell = self._ptr.cursor, self._ptr.dwell
        for i, (c, r) in enumerate(self._swatches):
            ui.swatch(p, c, r, ui.PALETTE[i], i == self._color, cursor, dwell)
        ui.button(p, self._next, tr("color_next"), cursor, dwell)
        ui.button(p, self._clear_btn, tr("color_clear"), cursor, dwell)
        ui.text(p, tr(self.animal.name), ox + size * 0.04, oy + size * 0.08, size * 0.05, "#80000000", align="left")
        self._ptr.draw_cursor(p)
