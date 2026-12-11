"""Go on an n x n board (port of Vivia's GoGame.kt): Chinese / area scoring, komi for White, Black (1) moves first.
Rules: captures, no suicide, simple ko (a move may not recreate the position before the opponent's last move), pass;
two passes in a row end the game. No Qt."""
from dataclasses import dataclass


@dataclass
class Trial:
    """Result of playing at a point: the new position, the number of captured stones, the new group's liberties."""
    board: list
    captures: int
    liberties: int


class GoGame:
    def __init__(self, n: int = 19):
        self.n = n
        self.komi = 7.5 if n >= 19 else 6.5
        self.reset()

    def reset(self) -> None:
        self.board = [0] * (self.n * self.n)
        self.turn, self.passes, self.over, self.last = 1, 0, False, -1
        self.captured = [0, 0, 0]       # stones captured BY colour 1 / 2
        self._before = None             # position before the previous move (for ko)

    def stone_at(self, r: int, c: int) -> int:
        return self.board[r * self.n + c]

    def trial(self, i: int) -> Trial | None:
        """What playing at `i` would give, or None if it is illegal."""
        if self.over or not 0 <= i < len(self.board) or self.board[i] != 0:
            return None
        b = list(self.board)
        b[i] = self.turn
        caps = 0
        for nb in self.neighbours(i):
            if b[nb] == 3 - self.turn:
                g = self._group(b, nb)
                if self._liberties(b, g) == 0:
                    for s in g:
                        b[s] = 0
                    caps += len(g)
        libs = self._liberties(b, self._group(b, i))
        if libs == 0 or self._before == b:      # suicide, ko
            return None
        return Trial(b, caps, libs)

    def place(self, r: int, c: int) -> bool:
        if not (0 <= r < self.n and 0 <= c < self.n):
            return False
        t = self.trial(r * self.n + c)
        if t is None:
            return False
        self._before, self.board = self.board, t.board
        self.captured[self.turn] += t.captures
        self.last, self.passes, self.turn = r * self.n + c, 0, 3 - self.turn
        return True

    def pass_turn(self) -> None:
        if self.over:
            return
        self._before = list(self.board)
        self.last = -1
        self.passes += 1
        self.turn = 3 - self.turn
        if self.passes >= 2:
            self.over = True

    def score(self) -> list[float]:
        """Area score: stones plus empty regions bordered by one colour only. Index 1 = Black, 2 = White (with komi)."""
        s = [0.0, 0.0, self.komi]
        seen = set()
        for i, v in enumerate(self.board):
            if v != 0:
                s[v] += 1.0
            elif i not in seen:
                region = self._group(self.board, i)
                seen.update(region)
                owners = {self.board[nb] for e in region for nb in self.neighbours(e) if self.board[nb] != 0}
                if len(owners) == 1:
                    s[owners.pop()] += float(len(region))
        return s

    def winner(self) -> int:
        """1 or 2 once the game is over, else 0."""
        if not self.over:
            return 0
        s = self.score()
        return 1 if s[1] > s[2] else 2

    def neighbours(self, i: int) -> list[int]:
        n = self.n
        r, c = divmod(i, n)
        out = []
        if r > 0:
            out.append(i - n)
        if r < n - 1:
            out.append(i + n)
        if c > 0:
            out.append(i - 1)
        if c < n - 1:
            out.append(i + 1)
        return out

    def _group(self, b: list, start: int) -> list[int]:
        """Connected points of the same value (stones of one colour, or an empty region) containing `start`."""
        v, seen, stack = b[start], {start}, [start]
        while stack:
            for nb in self.neighbours(stack.pop()):
                if b[nb] == v and nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        return list(seen)

    def _liberties(self, b: list, g: list[int]) -> int:
        return len({nb for s in g for nb in self.neighbours(s) if b[nb] == 0})
