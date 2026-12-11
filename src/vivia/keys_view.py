"""On-screen QWERTY (port of Vivia's KeyboardView.kt): hold the fingertip on a key to type it; keep holding to repeat."""
from PySide6.QtGui import QPainter

from . import ui
from .pointer import Pointer
from .strings import tr
from .view import View

DWELL_S, REPEAT_S, MAX_LEN = 0.23, 0.9, 40
SPACE, BACK, CLEAR = "SPACE", "⌫", "Clear"
ROWS = ("QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM")


class KeyboardView(View):
    title_key = "game_keys"
    hint_key = "hint_keys"

    def __init__(self, shell):
        super().__init__(shell)
        self.keys: list[tuple] = []          # (label, rect)
        self.typed = ""
        self._ptr = Pointer(DWELL_S)
        self._repeat_at = -1.0
        self._box = self._panel = ui.rect(0, 0, 0, 0)
        self._kw = 0.0

    def on_size_changed(self, w: float, h: float) -> None:
        f = ui.play_area(w, h)
        self._box = ui.rect(f.left(), f.top(), f.right(), f.top() + h * 0.16)
        self._panel = ui.rect(f.left(), self._box.bottom() + h * 0.02, f.right(), f.bottom())
        inner = ui.inset(self._panel, ui.PANEL_PAD)
        left, right, top = inner.left(), inner.right(), inner.top()
        self._kw = kw = (right - left) / 10
        gap = kw * 0.08
        kh = (inner.height() - 3 * gap) / 4
        self.keys = []
        for row, letters in enumerate(ROWS):
            x0, y = left + (10 - len(letters)) * kw / 2, top + row * (kh + gap)
            for i, ch in enumerate(letters):
                self.keys.append((ch, ui.rect(x0 + i * kw + gap, y, x0 + (i + 1) * kw - gap, y + kh)))
        y = top + 3 * (kh + gap)
        self.keys.append((SPACE, ui.rect(left + 2 * kw, y, left + 7 * kw - gap, y + kh)))
        self.keys.append((BACK, ui.rect(left + 7 * kw, y, left + 8.5 * kw - gap, y + kh)))
        self.keys.append((CLEAR, ui.rect(left + 8.5 * kw, y, right, y + kh)))
        self._ptr.radius = kw * 0.35
        self._ptr.clear()
        for label, r in self.keys:
            self._ptr.rect(r, lambda label=label: self._press(label))

    def primary(self) -> None:
        self.typed = ""

    def update(self, p, t: float) -> None:
        if self._ptr.move(p, self.width, self.height, t) is None:
            self._ptr.cancel()
            self._repeat_at = -1.0
        elif self._ptr.hold(t):
            self._repeat_at = t + REPEAT_S
        elif 0.0 <= self._repeat_at <= t:        # still holding: allow the same key again
            self._repeat_at = -1.0
            self._ptr.cancel()

    def _press(self, label: str) -> None:
        if label == SPACE:
            self.typed += " "
        elif label == BACK:
            self.typed = self.typed[:-1]
        elif label == CLEAR:
            self.typed = ""
        else:
            self.typed += label
        self.typed = self.typed[-MAX_LEN:]

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        if not self.keys:
            return
        ui.panel(p, self._panel)
        ui.panel(p, self._box, "#101010")
        box = self._box
        ui.text_mid(p, self.typed + "|", box.left() + self._kw * 0.2, box.center().y(), box.height() * 0.45, align="left")
        cursor, dwell = self._ptr.cursor, self._ptr.dwell
        for label, r in self.keys:
            shown = tr("key_space") if label == SPACE else tr("key_clear") if label == CLEAR else label
            ui.button(p, r, shown, cursor, dwell, text_scale=0.28 if len(label) > 1 else 0.45)
        self._ptr.draw_cursor(p)
