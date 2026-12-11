"""Pure rules of the Shapes & colours quiz (port of Vivia's ShapesGame.kt). Difficulty by score: first colour-only /
shape-only prompts, later also shape+colour. Every question has exactly one matching option and all options are
distinct (shape, colour) combos. No Qt."""
import random
from dataclasses import dataclass

SHAPES = ("circle", "square", "triangle", "star", "heart")      # the strings key of a shape is "shape_<name>"
OPTIONS, COLOURS, EASY_QUESTIONS = 4, 6, 6


@dataclass(frozen=True)
class ShapeOption:
    """A shape in a colour; `colour` indexes the colour_names strings (and the first six palette entries)."""
    shape: str
    colour: int


@dataclass(frozen=True, eq=False)
class ShapeQuestion:
    """What the prompt asks for: `shape` and/or `colour` (None = not constrained)."""
    shape: str | None
    colour: int | None
    options: tuple[ShapeOption, ...]
    answer: int

    def matches(self, o: ShapeOption) -> bool:
        return (self.shape is None or o.shape == self.shape) and (self.colour is None or o.colour == self.colour)


class ShapesGame:
    def __init__(self, rnd: random.Random | None = None):
        self._rnd = rnd or random.Random()
        self.score = 0
        self.question = self._generate()

    @property
    def level(self) -> int:
        """0 = single attribute only, 1 = both attributes."""
        return 0 if self.score < EASY_QUESTIONS else 1

    def next(self) -> None:
        self.question = self._generate()

    def choose(self, index: int) -> bool:
        """The child chose option `index`: True (+1, new question) when correct; wrong choices change nothing."""
        if index != self.question.answer:
            return False
        self.score += 1
        self.next()
        return True

    def reset(self) -> None:
        self.score = 0
        self.next()

    def _generate(self) -> ShapeQuestion:
        rnd = self._rnd
        kind = rnd.randrange(2) if self.level == 0 else 2      # 0 colour, 1 shape, 2 both
        cols = list(range(COLOURS))
        pick = rnd.randrange(OPTIONS)
        if kind == 0:        # distinct colours, shapes free
            opts = tuple(ShapeOption(rnd.choice(SHAPES), c) for c in rnd.sample(cols, OPTIONS))
            return ShapeQuestion(None, opts[pick].colour, opts, pick)
        if kind == 1:        # distinct shapes, colours free
            opts = tuple(ShapeOption(s, rnd.choice(cols)) for s in rnd.sample(SHAPES, OPTIONS))
            return ShapeQuestion(opts[pick].shape, None, opts, pick)
        # distinct combos; distractors share the shape or the colour with the target
        t = ShapeOption(rnd.choice(SHAPES), rnd.choice(cols))
        close = [ShapeOption(s, c) for s in SHAPES for c in cols
                 if (s == t.shape or c == t.colour) and (s, c) != (t.shape, t.colour)]
        opts = rnd.sample(close, OPTIONS - 1) + [t]
        rnd.shuffle(opts)
        return ShapeQuestion(t.shape, t.colour, tuple(opts), opts.index(t))
