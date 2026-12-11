"""Two-octave piano, C4..B5 (port of Vivia's PianoView.kt). A note sounds when a fingertip enters a key; it must leave
the key to play it again. All five fingertips play, so chords work."""
import math
import time

from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainter

from . import ui
from .pointer import Fingertip
from .view import View

FINGERS, WHITES, BLACK = 5, 14, 100
DEGREE = (0, 2, 4, 5, 7, 9, 11)
BLACK_AFTER = {0, 1, 3, 4, 5}
NAMES = "CDEFGAB"
LIT_S = 0.25


def has_black(white: int) -> bool:
    return white % 7 in BLACK_AFTER


def midi(key: int) -> int:
    """White keys are 0..13, a black key is BLACK + the index of the white key to its left."""
    if key >= BLACK:
        return 61 + (key - BLACK) // 7 * 12 + DEGREE[(key - BLACK) % 7]
    return 60 + key // 7 * 12 + DEGREE[key % 7]


class PianoView(View):
    title_key = "game_piano"
    hint_key = "hint_piano"

    def __init__(self, shell):
        super().__init__(shell)
        self._tips = [Fingertip() for _ in range(FINGERS)]       # one smoother per finger slot
        self._cursors: list = [None] * FINGERS
        self._last_key = [-1] * FINGERS                          # key each finger is on: a note sounds once per entry
        self._pressed_at: dict[int, float] = {}                  # key -> when it last sounded, for the highlight
        self._panel = ui.rect(0, 0, 0, 0)
        self._left = self._top = self._kw = self._wh = self._bw = self._bh = 0.0

    def on_size_changed(self, w: float, h: float) -> None:
        self._panel = panel = ui.play_area(w, h)
        self._left = panel.left() + ui.PANEL_PAD
        self._kw = (panel.right() - ui.PANEL_PAD - self._left) / WHITES
        self._top = panel.top() + ui.PANEL_PAD
        self._wh = panel.height() - 2 * ui.PANEL_PAD
        self._bw, self._bh = self._kw * 0.6, self._wh * 0.62

    def key_at(self, pt) -> int:
        x, y = pt
        if y < self._top or y > self._top + self._wh:
            return -1
        if y < self._top + self._bh:
            for i in range(WHITES - 1):
                cx = self._left + (i + 1) * self._kw
                if has_black(i) and cx - self._bw / 2 <= x <= cx + self._bw / 2:
                    return BLACK + i
        i = math.floor((x - self._left) / self._kw)
        return i if 0 <= i < WHITES else -1

    def update(self, p, t: float) -> None:
        self.update_tips([p] if p is not None else [], t)

    def update_tips(self, tips: list, t: float) -> None:
        for f in range(FINGERS):
            pt = self._tips[f].filter(tips[f] if f < len(tips) else None, self.width, self.height, t)
            self._cursors[f] = pt
            k = self.key_at(pt) if pt is not None else -1
            if k != self._last_key[f]:
                if k >= 0:
                    self.synth.play(midi(k))
                    self._pressed_at[k] = time.monotonic()
                self._last_key[f] = k

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        kw, left, top = self._kw, self._left, self._top
        if kw == 0:
            return
        ui.panel(p, self._panel)
        now = time.monotonic()
        lit = lambda key: now - self._pressed_at.get(key, -1e9) < LIT_S
        for i in range(WHITES):
            r = ui.rect(left + i * kw, top, left + (i + 1) * kw, top + self._wh)
            ui.fill(p, "#80DEEA" if lit(i) else "#FFFFFF")
            p.drawRect(r)
            ui.stroke(p, "#303030", kw * 0.03)
            p.drawRect(r)
            ui.text(p, f"{NAMES[i % 7]}{4 + i // 7}", r.center().x(), r.bottom() - kw * 0.2, kw * 0.3, "#808080")
        for i in range(WHITES - 1):
            if has_black(i):
                cx = left + (i + 1) * kw
                ui.fill(p, "#26C6DA" if lit(BLACK + i) else "#181818")
                p.drawRect(ui.rect(cx - self._bw / 2, top, cx + self._bw / 2, top + self._bh))
        ui.fill(p, "#FFC800")
        for c in self._cursors:
            if c is not None:
                p.drawEllipse(QPointF(*c), 14, 14)
