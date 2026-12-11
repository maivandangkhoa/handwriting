"""Bubbles (port of Vivia's BubbleView.kt): big lettered / numbered bubbles drift up; touch the one named in the
prompt with the fingertip to pop it. Wrong bubbles only wobble. OK (or the button) toggles letters / numbers."""
import math
import random
import time
from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter

from . import ui
from .bubble_game import BubbleGame
from .pointer import Pointer
from .strings import tr
from .view import View

COUNT = 7
POP_S, WOBBLE_S = 0.45, 0.5


@dataclass(eq=False)
class Bubble:
    sym: str
    x: float
    y: float
    r: float
    color: QColor
    phase: float
    wobble_at: float = 0.0
    popped_at: float = 0.0

    @property
    def alive(self) -> bool:
        return self.popped_at == 0.0


class BubbleView(View):
    title_key = "game_bubble"
    hint_key = "hint_bubble"

    def __init__(self, shell):
        super().__init__(shell)
        self._rnd = random.Random()
        self.game = BubbleGame(self._rnd)
        self._ptr = Pointer(0.4)
        self._bubbles: list[Bubble] = []
        self._last_touched: Bubble | None = None
        self._last_tick = 0.0
        self._mode_btn = self._panel = self._area = ui.rect(0, 0, 0, 0)
        self._r = self._speed = 0.0

    def on_size_changed(self, w: float, h: float) -> None:
        self._r, self._speed = h * 0.095, h * 0.045
        f = ui.play_area(w, h)
        self._panel = panel = ui.rect(f.left(), f.top(), f.right(), f.top() + h * 0.13)
        self._area = ui.rect(f.left(), panel.bottom() + h * 0.02, f.right(), f.bottom())
        self._mode_btn = ui.rect(panel.right() - panel.width() * 0.2 - 14, panel.top() + 14, panel.right() - 14,
                                 panel.bottom() - 14)
        self._ptr.radius = h * 0.05
        self._ptr.clear()
        self._ptr.rect(self._mode_btn, self.primary)
        self._restart()

    def _restart(self) -> None:
        self._bubbles.clear()
        self._last_touched, self._last_tick = None, 0.0
        if self._r > 0:
            for _ in range(COUNT):
                self._spawn(initial=True)

    def _spawn(self, initial: bool = False, sym: str | None = None) -> None:
        a, r, rnd = self._area, self._r, self._rnd
        x = a.left() + r + rnd.random() * (a.width() - 2 * r)
        y = a.top() + r + rnd.random() * (a.height() - 2 * r) if initial else a.bottom() + r
        color = ui.PALETTE[rnd.randrange(len(ui.PALETTE) - 1)]
        self._bubbles.append(Bubble(sym or self.game.random_symbol(), x, y, r, color, rnd.random() * 6.28))

    def _best_key(self) -> str:
        return "bubble_num" if self.game.numbers else "bubble_abc"   # letters and numbers are separate contests

    def _has_target(self) -> bool:
        return any(b.alive and b.sym == self.game.target and b.y > self._area.top() - self._r for b in self._bubbles)

    def _tick(self, now: float) -> None:
        """Advances the simulation to `now`; safe to call from both update() and draw()."""
        if self._r == 0:
            return
        dt = 0.0 if self._last_tick == 0 else min(now - self._last_tick, 0.3)
        self._last_tick = now
        top = self._area.top()
        for b in self._bubbles:
            if b.alive:
                b.y -= self._speed * dt
        self._bubbles = [b for b in self._bubbles
                         if not ((b.alive and b.y < top - 2 * self._r) or (not b.alive and now - b.popped_at > POP_S))]
        while sum(b.alive for b in self._bubbles) < COUNT:
            self._spawn()
        if not self._has_target():
            self._spawn(sym=self.game.target)

    def _bubble_at(self, pt) -> Bubble | None:
        return next((b for b in reversed(self._bubbles) if b.alive and math.dist(pt, (b.x, b.y)) <= b.r * 1.1), None)

    def update(self, p, t: float) -> None:
        now = time.monotonic()
        self._tick(now)
        pt = self._ptr.move(p, self.width, self.height, t)
        if self._ptr.hold(t):
            return
        b = self._bubble_at(pt) if pt is not None else None
        if b is not None and b is not self._last_touched:
            if self.game.touch(b.sym):
                self.scores.record(self._best_key(), self.game.score)
                b.popped_at = now
                self.synth.play(72 + self._rnd.randrange(12))
            else:
                b.wobble_at = now
        self._last_touched = b

    def primary(self) -> None:
        self.game.toggle_mode()
        self._restart()

    def draw(self, p: QPainter) -> None:
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        if self._r == 0:
            return
        now = time.monotonic()
        self._tick(now)
        ui.panel(p, self._area)
        p.save()
        p.setClipRect(self._area, Qt.IntersectClip)
        for b in self._bubbles:
            self._draw_bubble(p, b, now)
        p.restore()
        self._draw_prompt(p)
        self._ptr.draw_cursor(p, 14)

    def _draw_bubble(self, p: QPainter, b: Bubble, now: float) -> None:
        if not b.alive:      # burst: droplets flying outwards and fading
            t = min(max((now - b.popped_at) / POP_S, 0.0), 1.0)
            ui.fill(p, ui.with_alpha(b.color, int(255 * (1 - t))))
            for i in range(8):
                ang, d, rr = i * math.pi / 4, b.r * (0.8 + t), b.r * 0.22 * (1 - t * 0.5)
                p.drawEllipse(QPointF(b.x + math.cos(ang) * d, b.y + math.sin(ang) * d), rr, rr)
            return
        wob = now - b.wobble_at
        dx = math.sin(wob * 1000 / 35.0) * b.r * 0.15 * (1 - wob / WOBBLE_S) if b.wobble_at and wob < WOBBLE_S else 0.0
        cx = b.x + dx + math.sin(now / 0.9 + b.phase) * b.r * 0.12
        ui.fill(p, ui.with_alpha(b.color, 215))
        p.drawEllipse(QPointF(cx, b.y), b.r, b.r)
        ui.fill(p, ui.with_alpha("#FFFFFF", 90))     # highlight
        p.drawEllipse(QPointF(cx - b.r * 0.4, b.y - b.r * 0.4), b.r * 0.22, b.r * 0.22)
        dark = b.color in (ui.WHITE, ui.PALETTE[2])
        ui.text_mid(p, b.sym, cx, b.y, b.r * 1.1, "#202020" if dark else "#FFFFFF", bold=True)

    def _draw_prompt(self, p: QPainter) -> None:
        panel, g = self._panel, self.game
        cy = panel.center().y()
        ui.panel(p, panel)
        ui.button(p, self._mode_btn, tr("bubble_letters" if g.numbers else "bubble_numbers"), self._ptr.cursor,
                  self._ptr.dwell)
        ui.text_mid(p, tr("bubble_prompt_number" if g.numbers else "bubble_prompt_letter", g.target),
                    (panel.left() + self._mode_btn.left()) / 2, cy, panel.height() * 0.5, bold=True)
        best = self.scores.best(self._best_key())
        score = tr("score_label", g.score) + ("  " + tr("best_paren", best) if best is not None else "")
        ui.text_mid(p, score, panel.left() + panel.height() * 0.4, cy, panel.height() * 0.4, "#FFC800", align="left",
                    bold=True)
