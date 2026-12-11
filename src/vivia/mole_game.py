"""Whack-a-mole rules on a 3x3 grid, driven by an external clock in seconds (port of Vivia's MoleGame.kt). No Qt."""
import random

HOLES = 9
ROUND_S = 60.0


class MoleGame:
    def __init__(self, rnd: random.Random | None = None):
        self._rnd = rnd or random.Random()
        self.score = 0
        self.mole = -1            # hole index 0..8, -1 = none showing
        self.over = False
        self._start = self._shown_at = self._next_at = self._now = 0.0
        self._last_hole = -1

    def start(self, t: float) -> None:
        self.score, self.mole, self.over = 0, -1, False
        self._start = self._now = t
        self._next_at = t + 0.8

    def time_left(self) -> float:
        return max(0.0, ROUND_S - (self._now - self._start))

    def age(self) -> float:
        """Fraction of the current mole's life used (0..1); 0 when none."""
        return 0.0 if self.mole < 0 else (self._now - self._shown_at) / self._life_s()

    def _life_s(self) -> float:
        """Slower at the start: 2.6 s up, shrinking to 1.8 s by the end of the round."""
        return 2.6 - 0.8 * min(max((self._now - self._start) / ROUND_S, 0.0), 1.0)

    def tick(self, t: float) -> None:
        if self.over:
            return
        self._now = t
        if t - self._start >= ROUND_S:
            self.over, self.mole = True, -1
            return
        if self.mole >= 0 and t - self._shown_at >= self._life_s():
            self.mole, self._next_at = -1, t + 0.5
        if self.mole < 0 and t >= self._next_at:
            h = self._rnd.randrange(HOLES)
            if h == self._last_hole:
                h = (h + 1 + self._rnd.randrange(HOLES - 1)) % HOLES
            self.mole = self._last_hole = h
            self._shown_at = t

    def touch(self, h: int) -> bool:
        """The fingertip is in hole `h` (-1 = none). True when the mole was whacked."""
        if self.over or h < 0 or h != self.mole:
            return False
        self.score += 1
        self.mole, self._next_at = -1, self._now + 0.6
        return True
