"""Pure rules of the Bubbles game: which symbols exist in a mode, picking targets (port of Vivia's BubbleGame.kt).
No Qt."""
import random

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DIGITS = "0123456789"


class BubbleGame:
    def __init__(self, rnd: random.Random | None = None):
        self._rnd = rnd or random.Random()
        self.numbers = False
        self.score = 0
        self.target = " "
        self.new_target()

    @property
    def symbols(self) -> str:
        return DIGITS if self.numbers else LETTERS

    def toggle_mode(self) -> None:
        """Switches letters <-> numbers, resets the score and picks a new target."""
        self.numbers = not self.numbers
        self.score, self.target = 0, " "
        self.new_target()

    def new_target(self) -> None:
        """Picks a new target different from the previous one."""
        while True:
            t = self._rnd.choice(self.symbols)
            if t != self.target or len(self.symbols) <= 1:
                break
        self.target = t

    def random_symbol(self) -> str:
        """A random symbol for a new bubble; about every third one is the target so it is easy to find."""
        return self.target if self._rnd.randrange(3) == 0 else self._rnd.choice(self.symbols)

    def touch(self, symbol: str) -> bool:
        """Touching `symbol`: True (and +1, new target) when correct, False for a wrong bubble (no penalty)."""
        if symbol != self.target:
            return False
        self.score += 1
        self.new_target()
        return True
