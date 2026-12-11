"""The one fingertip-as-mouse input of every Vivia screen (port of Vivia's Pointer.kt, Dwell.kt, PointerApp.kt).

A point is an (x, y) tuple. `Pointer` smooths the fingertip, shows the cursor and turns "hold still on a target" into
a click; a view registers its click targets at layout time (`clear` + `rect` / `circle` / `area`) and calls `update`
(or `move` then `hold`) each frame. Times are seconds on one monotonic clock.
"""
import logging
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter

log = logging.getLogger(__name__)
Pt = tuple[float, float]
HOLD_S = 0.4
CURSOR_MIN_CUTOFF = 0.7   # Hz; Vivia's 1.5 let a far-off, still finger jitter the cursor across Go points


class Press:
    """How a press is made now, for every Dwell: set by the projector app from the two-camera touch (a touch on the
    wall presses at once, and holding takes a third of the time); left as is with one camera."""
    touched_at = -1.0     # when the fingertip last reached the wall; negative = never
    hold_scale = 1.0
    FRESH_S = 0.2
    TWO_CAMERA_HOLD = 1.0 / 3

    @classmethod
    def reset(cls) -> None:
        cls.touched_at, cls.hold_scale = -1.0, 1.0


class OneEuro:
    """One Euro filter (Casiez et al.) for one value with explicit timestamps: steady at rest, low lag while moving."""

    def __init__(self, min_cutoff: float = 1.5, beta: float = 0.01, d_cutoff: float = 1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self._x = None
        self._dx = self._t = 0.0

    def reset(self) -> None:
        self._x = None

    def filter(self, value: float, t: float) -> float:
        if self._x is None:
            self._x, self._dx, self._t = value, 0.0, t
            return value
        dt = max(t - self._t, 1e-3)
        self._t = t
        self._dx += self._alpha(self.d_cutoff, dt) * ((value - self._x) / dt - self._dx)
        self._x += self._alpha(self.min_cutoff + self.beta * abs(self._dx), dt) * (value - self._x)
        return self._x

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        return 1.0 / (1.0 + 1.0 / (2 * math.pi * cutoff) / dt)


class Fingertip:
    """Smooths the normalised fingertip into view pixels; None (hand lost) resets the filters."""

    def __init__(self, min_cutoff: float = 1.5):
        self._fx, self._fy = OneEuro(min_cutoff), OneEuro(min_cutoff)

    def filter(self, p: Pt | None, w: float, h: float, t: float) -> Pt | None:
        if p is None:
            self._fx.reset()
            self._fy.reset()
            return None
        return (self._fx.filter(p[0] * w, t), self._fy.filter(p[1] * h, t))


class Dwell:
    """Point-and-hold: a fingertip kept within `radius` of where the hold began for `hold_s` counts as one tap. It
    fires once; the finger must leave the radius before it can fire again. With two cameras (Press) the hold is
    shorter, and a fingertip reaching the wall fires at once."""

    def __init__(self, hold_s: float = 0.2, radius: float = 1.0):
        self.hold_s, self.radius = hold_s, radius
        self.anchor: Pt | None = None     # where the current hold began
        self.progress = 0.0               # 0..1 of the current hold (0 once fired or when there is no hold)
        self.by_touch = False             # whether the last fire was a touch on the wall (else a hold)
        self._start = 0.0
        self._fired = False
        self._handled_touch = -1.0        # Press.touched_at of the last touch this dwell has seen

    def reset(self) -> None:
        self.anchor, self._fired, self.progress = None, False, 0.0

    def lock(self, p: Pt) -> None:
        """Mark the hold at `p` as already fired (even if a click handler reset us): the finger must leave to re-arm."""
        self.anchor, self._fired, self.progress = p, True, 0.0

    def holding_on(self, inside) -> bool:
        """A hold is filling and it began on the control `inside(point)` describes."""
        return self.progress > 0 and self.anchor is not None and bool(inside(self.anchor))

    def update(self, p: Pt | None, t: float) -> bool:
        """Feed the latest pointer (None = hand lost). True on the frame the hold completes."""
        at = Press.touched_at     # a touch that began before this view showed up (e.g. the one that opened it) is not a tap
        touched = at > self._handled_touch and t - at < Press.FRESH_S
        self._handled_touch = max(self._handled_touch, at)
        if p is None:
            self.reset()
            return False
        if touched:
            self.anchor, self._start, self._fired, self.progress, self.by_touch = p, t, True, 0.0, True
            return True
        a = self.anchor
        if a is None or math.dist(p, a) > self.radius:
            self.anchor, self._start, self._fired, self.progress = p, t, False, 0.0
            return False
        if self._fired:
            return False
        self.progress = min(max((t - self._start) / (self.hold_s * Press.hold_scale), 0.0), 1.0)
        if self.progress >= 1.0:
            self._fired, self.progress, self.by_touch = True, 0.0, False
            return True
        return False


class Pointer:
    CURSOR = QColor("#FFC800")

    def __init__(self, hold_s: float = HOLD_S, radius: float = 1.0):
        self.hold_s = hold_s
        self._tip = Fingertip(CURSOR_MIN_CUTOFF)
        self._targets: list[tuple] = []       # (contains(point) -> bool, on_click(point))
        self.dwell = Dwell(hold_s, radius)
        self.cursor: Pt | None = None         # smoothed fingertip in view pixels, None when there is no hand

    @property
    def radius(self) -> float:
        """How far (px) the fingertip may wander during a hold."""
        return self.dwell.radius

    @radius.setter
    def radius(self, v: float) -> None:
        self.dwell.radius = v

    def clear(self) -> None:
        self._targets.clear()
        self.dwell.reset()

    def area(self, contains, on_click) -> None:
        """`contains(point) -> bool`, `on_click(point)`."""
        self._targets.append((contains, on_click))

    def rect(self, r: QRectF, on_click) -> None:
        self.area(lambda p: r.contains(QPointF(*p)), lambda p: on_click())

    def circle(self, c: Pt, r: float, on_click) -> None:
        self.area(lambda p: math.dist(p, c) <= r * 1.2, lambda p: on_click())

    def hovering(self) -> bool:
        """True while the cursor is over a registered target."""
        return self.cursor is not None and any(inside(self.cursor) for inside, _ in self._targets)

    def move(self, p: Pt | None, w: float, h: float, t: float) -> Pt | None:
        """Smooth `p` (normalised 0..1, None = hand lost) into view pixels; does not click."""
        self.cursor = self._tip.filter(p, w, h, t)
        return self.cursor

    def hold(self, t: float) -> bool:
        """Advance the hold on the current cursor; fires the target under it when the hold completes."""
        p = self.cursor
        if not self.dwell.update(p, t) or p is None:
            return False
        for i, (inside, on_click) in enumerate(self._targets):
            if inside(p):
                log.info("click target#%d @%d,%d by %s", i, p[0], p[1], "touch" if self.dwell.by_touch
                         else f"hold {self.dwell.hold_s * Press.hold_scale:.2f}s")
                on_click(p)
                self.dwell.lock(p)   # handlers often reset the dwell; a finger left on a button must not re-fire
                return True
        return False

    def cancel(self) -> None:
        self.dwell.reset()

    def update(self, p: Pt | None, w: float, h: float, t: float) -> bool:
        """`move` then `hold`; True if a target was clicked."""
        self.move(p, w, h, t)
        return self.hold(t)

    def draw_cursor(self, painter: QPainter, radius: float = 12.0) -> None:
        if self.cursor is not None:
            painter.setPen(Qt.NoPen)
            painter.setBrush(self.CURSOR)
            painter.drawEllipse(QPointF(*self.cursor), radius, radius)
