"""Typing state: fingertips -> key presses -> text. No Qt, no camera."""
from collections.abc import Callable

from . import config
from .filters import OneEuroFilter2D
from .keyboard_layout import Key, key_at
from .press_detector import PressDetector, scale_for_sensitivity
from .typing_eval import TypingEvaluator

Point = tuple[float, float]

# MediaPipe fingertip landmarks: 4 thumb, 8 index, 12 middle, 16 ring, 20 pinky.
FINGERTIPS = {"thumb": 4, "index": 8, "middle": 12, "ring": 16, "pinky": 20}


class TypingSession:
    def __init__(self):
        self.text = ""             # what the camera "typed"
        self.actual_text = ""      # what the real keyboard typed (ground truth, for comparison)
        self.evaluator = TypingEvaluator()
        self.fingertips: dict[str, Point] = {}   # smoothed positions in key units
        self.last_fired: tuple[Key, float] | None = None
        self._now = 0.0
        self._clock: Callable[[], float] = lambda: self._now
        self._filters: dict[str, OneEuroFilter2D] = {}
        self._mfilters: dict[str, OneEuroFilter2D] = {}
        self._detector = PressDetector()
        self.allow: Callable[[str, float], bool] | None = None   # optional veto on a detected press (fid, now)
        self.set_sensitivity(config.TYPING_SENSITIVITY)

    def set_sensitivity(self, level: float) -> None:
        """1..10; higher = smaller finger movements count as a press (and more false presses)."""
        self._detector.scale = scale_for_sensitivity(level)

    def clear(self) -> None:
        self.text = self.actual_text = ""
        self.evaluator.clear()
        self.last_fired = None

    def update(self, points: dict[str, Point], now: float, motion: dict[str, Point] | None = None) -> list[Key]:
        """`points`: fingertip id ("Left-index", ...) -> position in key units. Returns the keys fired this frame.
        `motion` (optional): the same ids -> the position the press detector should watch instead, e.g. relative to
        the wrist, so a hand travelling as a whole does not look like fingers pressing."""
        self._now = now
        self._detector.retain_only(points)
        for fid in set(self._filters) - set(points):
            del self._filters[fid]
        for fid in set(self._mfilters) - set(points):
            del self._mfilters[fid]
        fired: list[Key] = []
        self.fingertips = {}
        for fid, pt in points.items():
            flt = self._filters.setdefault(
                fid, OneEuroFilter2D(config.TYPING_FILTER_MIN_CUTOFF, config.TYPING_FILTER_BETA, clock=self._clock))
            smooth = flt.update(pt)
            self.fingertips[fid] = smooth
            watched = smooth
            if motion is not None and fid in motion:
                watched = self._mfilters.setdefault(fid, OneEuroFilter2D(
                    config.TYPING_FILTER_MIN_CUTOFF, config.TYPING_FILTER_BETA, clock=self._clock)).update(motion[fid])
            if not self._detector.update(fid, watched, now):
                continue
            key = key_at(*smooth)
            if key is None or key.char is None or (fid.endswith("thumb") and key.char != " "):
                continue  # outside the keyboard, a modifier, or a thumb away from the space bar
            if self.allow is not None and not self.allow(fid, now):
                continue
            self._apply(key.char)
            self.evaluator.add_pred(key.char, now)
            self.last_fired = (key, now)
            fired.append(key)
        return fired

    def real_key(self, char: str, now: float) -> None:
        """A keystroke reported by the OS (already reduced to its layout character)."""
        self.actual_text = self.actual_text[:-1] if char == "\b" else self.actual_text + char
        self.evaluator.add_truth(char, now)

    def active_keys(self) -> set[Key]:
        return {k for p in self.fingertips.values() if (k := key_at(*p)) is not None}

    def _apply(self, char: str) -> None:
        self.text = self.text[:-1] if char == "\b" else self.text + char
