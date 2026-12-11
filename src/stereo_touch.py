"""Real touch from two cameras (port of vivia's TouchSensor).

Each camera's calibration maps the wall plane, so a fingertip ON the wall lands on the same canvas point from both; a
fingertip in front of it lands on two points pulled apart along one direction set by where the cameras stand
(parallax, camera_pose.lean). vivia measured touching 0.3–2.5 % of the screen apart and hovering 5–10 cm 9–49 %, almost
all of it along that direction, while across it (each camera picking a slightly different point of the fingertip) the
error reached 10 %: so only the part along `dir` counts.

Frames are paired by when they were taken (within STEREO_PAIR_S, looking back through the other camera's recent
frames), not by when their detection arrives. The median of the last STEREO_WINDOW pairs drives `touching`, with
hysteresis; besides the fixed bounds a touch ends once the median has risen STEREO_RISE above its lowest during the touch
(a tap lifts the finger only a little), and the next one begins once it has fallen STEREO_RISE below its highest since.
`pressed` adds a short hold (STEREO_HOLD_S) so a finger brushing past does not press. Points are in canvas widths.
Called from the UI thread only.
"""
import math
from collections import deque

from . import config

Point = tuple[float, float]


class StereoTouch:
    def __init__(self):
        self.dir: Point | None = None     # parallax direction: camera "A" point minus camera "B" point while hovering
        self.reset()

    def reset(self) -> None:
        self._frames = {"A": deque(), "B": deque()}     # (taken_at, point | None), the last STEREO_HISTORY_S
        self._arrived: dict[str, tuple[float, Point | None]] = {}
        self._depths: deque[float] = deque(maxlen=config.STEREO_WINDOW)
        self._both_at = -math.inf
        self._low, self._high = 0.0, math.inf
        self._since = 0.0
        self.touching = False
        self.depth = 0.0         # median parallax along dir of the last pairs, for the diagnostics
        self.both_see = False

    def orient(self, direction: Point) -> None:
        self.dir = direction

    def recent(self, now: float) -> bool:
        """Both cameras saw the hand a moment ago (a touch outlives a short gap in one of them)."""
        return now - self._both_at <= config.STEREO_GAP_S

    def pressed(self, now: float) -> bool:
        """Touching for at least STEREO_HOLD_S."""
        return self.touching and now - self._since >= config.STEREO_HOLD_S

    def update(self, cam: str, p: Point | None, taken_at: float, now: float) -> None:
        """Camera `cam` ("A" or "B") saw the index fingertip at canvas point `p` (canvas widths; None = no hand near the
        canvas) in the frame taken at `taken_at`, arriving `now` (both time.monotonic())."""
        other = "B" if cam == "A" else "A"
        self._arrived[cam] = (now, p)
        frames = self._frames[cam]
        frames.append((taken_at, p))
        while frames[0][0] < taken_at - config.STEREO_HISTORY_S:
            frames.popleft()
        seen = self._arrived.get(other)
        self.both_see = p is not None and seen is not None and seen[1] is not None and now - seen[0] <= config.STEREO_SEE_S
        if not self.both_see:
            if now - self._both_at > config.STEREO_GAP_S:
                self._gone()
            return
        self._both_at = now
        candidates = [f for f in self._frames[other] if f[1] is not None]
        if not candidates:
            return
        o_at, o_p = min(candidates, key=lambda f: abs(f[0] - taken_at))
        if abs(o_at - taken_at) > config.STEREO_PAIR_S:
            return
        a, b = (p, o_p) if cam == "A" else (o_p, p)
        dx, dy = a[0] - b[0], a[1] - b[1]
        u = self.dir
        n = math.hypot(*u) if u is not None else 0.0
        signed = math.hypot(dx, dy) if n < 1e-3 else (dx * u[0] + dy * u[1]) / n
        if signed < -config.STEREO_REVERSE:      # a fingertip is never behind the wall: a camera jumped to another point
            return
        self._depths.append(abs(signed))
        self.depth = sorted(self._depths)[len(self._depths) // 2]
        if self.touching:
            self._low = min(self._low, self.depth)
            if self.depth > config.STEREO_LEAVE or self.depth >= self._low + config.STEREO_RISE:
                self.touching, self._high = False, self.depth
        else:
            self._high = max(self._high, self.depth)
            if (len(self._depths) == config.STEREO_WINDOW and self.depth <= config.STEREO_ENTER
                    and self.depth <= self._high - config.STEREO_RISE):
                self.touching, self._low, self._since = True, self.depth, now

    def _gone(self) -> None:
        """One camera lost the hand for longer than STEREO_GAP_S. A finger that was on the wall may still be there when
        it comes back: the next touch needs a lift first, or that one touch would press twice."""
        if self.touching:
            self._high = self.depth
        self._depths.clear()
        self.touching = False

    def text(self) -> str:
        state = "TOUCH" if self.touching else "hover"
        return f"2-camera touch: {state}  parallax {self.depth:.3f} (touch < {config.STEREO_ENTER})  both see: {self.both_see}"
