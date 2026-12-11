"""Left-hand game list, drawn over the whole content area (port of Vivia's MenuView.kt). Hold the fingertip on an
entry to start it; the last row holds one flag per language."""
from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter

from . import flags, ui
from .pointer import Pointer
from .strings import LANGUAGES

DWELL_S = 0.4


class MenuView:
    def __init__(self):
        self.items: list[str] = []
        self.selected = 0
        self.language = "en"
        self.on_select = lambda index: None
        self.on_language = lambda tag: None
        self.width = self.height = 0.0
        self._ptr = Pointer(DWELL_S)
        self._inside = False
        self._col_right = 0.0

    @property
    def _cursor(self):
        return self._ptr.cursor if self._inside else None

    def set_items(self, items: list[str]) -> None:
        self.items = items
        if self.width > 0:
            self._layout_targets()

    def resize(self, w: float, h: float) -> None:
        self.width, self.height = float(w), float(h)
        self._col_right = w * 0.14
        self._ptr.radius = w * 0.02
        self._layout_targets()

    def _rect(self, i: int) -> QRectF:
        rows = len(self.items) + 1                 # games + the language row
        gap, top0 = self.height * 0.008, self.height * 0.02
        h = (self.height * 0.98 - top0 - gap * (rows - 1)) / rows
        top = top0 + i * (h + gap)
        return ui.rect(self.width * 0.012, top, self._col_right, top + h)

    def _flag_rect(self, k: int) -> QRectF:
        """Cell `k` of the language row: the last row split into one cell per language."""
        row = self._rect(len(self.items))
        gap = row.width() * 0.04
        w = (row.width() - gap * (len(LANGUAGES) - 1)) / len(LANGUAGES)
        return ui.rect(row.left() + k * (w + gap), row.top(), row.left() + k * (w + gap) + w, row.bottom())

    def _layout_targets(self) -> None:
        self._ptr.clear()
        for i in range(len(self.items)):
            self._ptr.rect(self._rect(i), lambda i=i: self.on_select(i) if i != self.selected else None)
        for k, tag in enumerate(LANGUAGES):
            self._ptr.rect(self._flag_rect(k), lambda tag=tag: self.on_language(tag) if tag != self.language else None)

    def update(self, p, t: float) -> bool:
        """True while the fingertip is in the column, so the running game can ignore it."""
        pt = self._ptr.move(p, self.width, self.height, t)
        self._inside = pt is not None and pt[0] <= self._col_right + self.width * 0.01
        if not self._inside:
            self._ptr.cancel()
            return False
        self._ptr.hold(t)
        return True

    def draw(self, p: QPainter) -> None:
        if self._col_right == 0 or not self.items:
            return
        first, last = self._rect(0), self._rect(len(self.items))
        ui.panel(p, ui.inset(ui.rect(first.left(), first.top(), self._col_right, last.bottom()), -ui.PANEL_PAD))
        dwell = self._ptr.dwell
        for i, name in enumerate(self.items):
            ui.button(p, self._rect(i), name, self._cursor, dwell, active=i == self.selected,
                      holdable=i != self.selected, text_scale=0.5)
        for k, tag in enumerate(LANGUAGES):
            cell, on = self._flag_rect(k), tag == self.language
            ui.button(p, cell, "", self._cursor, dwell, active=on, holdable=not on)
            fw = cell.width() * 0.74
            fh = fw * 2 / 3
            c = cell.center()
            flags.draw(p, tag, ui.rect(c.x() - fw / 2, c.y() - fh / 2, c.x() + fw / 2, c.y() + fh / 2), 255 if on else 110)
        if self._inside:
            self._ptr.draw_cursor(p)
