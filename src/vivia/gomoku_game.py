"""Five-in-a-row on an n x n board (port of Vivia's GomokuGame.kt); black (1) moves first. `winner` is 0 while
playing, 1 / 2 for a win, DRAW when the board is full. No Qt."""
DRAW = 3
DIRS = ((0, 1), (1, 0), (1, 1), (1, -1))


class GomokuGame:
    def __init__(self, n: int = 15):
        self.n = n
        self.reset()

    def reset(self) -> None:
        self.board = [0] * (self.n * self.n)
        self.turn, self.winner, self.last = 1, 0, -1
        self._moves = 0

    def stone_at(self, r: int, c: int) -> int:
        return self.board[r * self.n + c]

    def place(self, r: int, c: int) -> bool:
        """False if the move is illegal (occupied, off board, or the game is over)."""
        n = self.n
        if self.winner != 0 or not (0 <= r < n and 0 <= c < n) or self.board[r * n + c] != 0:
            return False
        self.board[r * n + c] = self.turn
        self.last = r * n + c
        self._moves += 1
        self.winner = self.turn if self._has_five(r, c) else DRAW if self._moves == n * n else 0
        if self.winner == 0:
            self.turn = 3 - self.turn
        return True

    def _has_five(self, r: int, c: int) -> bool:
        n, me = self.n, self.board[r * self.n + c]
        for dr, dc in DIRS:
            count = 1
            for sign in (1, -1):
                rr, cc = r + sign * dr, c + sign * dc
                while 0 <= rr < n and 0 <= cc < n and self.board[rr * n + cc] == me:
                    count += 1
                    rr, cc = rr + sign * dr, cc + sign * dc
            if count >= 5:
                return True
        return False
