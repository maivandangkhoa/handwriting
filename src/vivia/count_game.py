"""Pure rules of the Counting game (port of Vivia's CountGame.kt): a question shows `count` objects of one `kind` and
OPTIONS distinct answer numbers (1..MAX_COUNT), exactly one correct. The count range grows slowly with the number of
correct answers. No Qt."""
import random

OPTIONS, MAX_COUNT, START_MAX = 3, 10, 3
KINDS, COLS, ROWS = 3, 5, 2


class CountGame:
    def __init__(self, rnd: random.Random | None = None):
        self._rnd = rnd or random.Random()
        self.score = 0
        self.count = 1
        self.kind = 0
        self.options: list[int] = []      # answer numbers, one of them equal to `count`
        self.xs: list[float] = []         # object positions inside the play area, each 0..1, jittered inside
        self.ys: list[float] = []         # distinct grid cells
        self._wrong = [False] * OPTIONS
        self.next()

    @property
    def level(self) -> int:
        """Largest number that can be asked at the current score: 3, then +1 every 2 correct answers, capped at 10."""
        return min(MAX_COUNT, START_MAX + self.score // 2)

    def is_wrong(self, i: int) -> bool:
        return self._wrong[i]

    def next(self) -> None:
        """Builds a new question (different count and kind from the previous one when possible)."""
        rnd, prev, prev_kind = self._rnd, self.count, self.kind
        while True:
            self.count = 1 + rnd.randrange(self.level)
            if self.count != prev or self.level <= 1:
                break
        while self.kind == prev_kind:
            self.kind = rnd.randrange(KINDS)
        self.options = self._make_options(self.count)
        self._wrong = [False] * OPTIONS
        cells = rnd.sample(range(COLS * ROWS), self.count)
        self.xs = [(c % COLS + 0.5 + (rnd.random() - 0.5) * 0.3) / COLS for c in cells]
        self.ys = [(c // COLS + 0.5 + (rnd.random() - 0.5) * 0.3) / ROWS for c in cells]

    def _make_options(self, answer: int) -> list[int]:
        """Correct answer and distractors, distinct, shuffled; distractors prefer values near `answer`."""
        near = [v for v in range(answer - 2, answer + 3) if 1 <= v <= MAX_COUNT and v != answer]
        far = [v for v in range(1, MAX_COUNT + 1) if v != answer and v not in near]
        self._rnd.shuffle(near)
        self._rnd.shuffle(far)
        options = [answer] + (near + far)[:OPTIONS - 1]
        self._rnd.shuffle(options)
        return options

    def answer(self, i: int) -> bool:
        """Answers with button `i`: True (and +1 score) when correct; a wrong button is only marked, no penalty."""
        if not 0 <= i < OPTIONS or self._wrong[i]:
            return False
        if self.options[i] == self.count:
            self.score += 1
            return True
        self._wrong[i] = True
        return False
