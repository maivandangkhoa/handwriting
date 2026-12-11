"""Pattern-scoring Gomoku player (port of Vivia's GomokuAI.kt): picks the cell with the best attack + defence value
near existing stones. No Qt."""
from .gomoku_game import DIRS, GomokuGame


def best(g: GomokuGame) -> int:
    """Board index (r * n + c) to play for the side to move, or -1 if the board is full."""
    n, me = g.n, g.turn
    foe = 3 - me
    if not any(g.board):
        return (n // 2) * n + n // 2
    best_idx, best_score = -1, -1.0
    for r in range(n):
        for c in range(n):
            if g.board[r * n + c] != 0 or not _near_stone(g, r, c):
                continue
            s = _value(g, r, c, me) + 0.95 * _value(g, r, c, foe) + _centre_bonus(n, r, c)
            if s > best_score:
                best_score, best_idx = s, r * n + c
    return best_idx


def _centre_bonus(n: int, r: int, c: int) -> float:
    return 1.0 - (abs(r - n // 2) + abs(c - n // 2)) * 0.02


def _near_stone(g: GomokuGame, r: int, c: int) -> bool:
    n = g.n
    return any(g.board[rr * n + cc] for rr in range(max(r - 2, 0), min(r + 3, n))
               for cc in range(max(c - 2, 0), min(c + 3, n)))


def _value(g: GomokuGame, r: int, c: int, who: int) -> float:
    """Value for `who` of putting a stone on (r, c), summed over the four lines through it."""
    n, total = g.n, 0.0
    for dr, dc in DIRS:
        length, open_ends = 1, 0
        for sign in (1, -1):
            rr, cc = r + sign * dr, c + sign * dc
            while 0 <= rr < n and 0 <= cc < n and g.board[rr * n + cc] == who:
                length += 1
                rr, cc = rr + sign * dr, cc + sign * dc
            if 0 <= rr < n and 0 <= cc < n and g.board[rr * n + cc] == 0:
                open_ends += 1
        if length >= 5:
            total += 1_000_000.0
        elif open_ends == 0:
            pass
        elif length == 4:
            total += 100_000.0 if open_ends == 2 else 10_000.0
        elif length == 3:
            total += 5_000.0 if open_ends == 2 else 500.0
        elif length == 2:
            total += 200.0 if open_ends == 2 else 20.0
        else:
            total += 1.0
    return total
