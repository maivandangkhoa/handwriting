"""Pure rules of Memory match (port of Vivia's MemoryGame.kt): `pairs` pairs shuffled into a deck; flip two cards,
matches stay up, mismatches wait for `resolve_mismatch`. No Qt."""
import random
from enum import Enum


class Flip(Enum):
    IGNORED = 0
    FIRST = 1
    MATCH = 2
    MISMATCH = 3


class MemoryGame:
    def __init__(self, pairs: int = 6, rnd: random.Random | None = None):
        self.pairs = pairs
        self._rnd = rnd or random.Random()
        self.reset()

    @property
    def size(self) -> int:
        return self.pairs * 2

    @property
    def mismatch_pending(self) -> bool:
        """True while two non-matching cards are face up and waiting to be turned back."""
        return self._second >= 0

    @property
    def won(self) -> bool:
        return bool(self._done) and all(self._done)

    def reset(self) -> None:
        self.deck = [i // 2 for i in range(self.size)]
        self._rnd.shuffle(self.deck)
        self._up = [False] * self.size
        self._done = [False] * self.size
        self._first = self._second = -1
        self.moves = 0

    def is_face_up(self, i: int) -> bool:
        return self._up[i]

    def is_matched(self, i: int) -> bool:
        return self._done[i]

    def flip(self, i: int) -> Flip:
        if not 0 <= i < self.size or self._up[i] or self.mismatch_pending or self.won:
            return Flip.IGNORED
        self._up[i] = True
        if self._first < 0:
            self._first = i
            return Flip.FIRST
        self.moves += 1
        if self.deck[self._first] == self.deck[i]:
            self._done[self._first] = self._done[i] = True
            self._first = -1
            return Flip.MATCH
        self._second = i
        return Flip.MISMATCH

    def resolve_mismatch(self) -> None:
        """Turn the two mismatched cards face down again."""
        if not self.mismatch_pending:
            return
        self._up[self._first] = self._up[self._second] = False
        self._first = self._second = -1
