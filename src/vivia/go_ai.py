"""Small heuristic Go player (port of Vivia's GoAI.kt): prefers captures and safe, connected moves, never fills its
own eyes, passes when out of sensible moves or the opponent passed. No Qt."""
import random

from .go_game import GoGame


def best(g: GoGame, rnd: random.Random | None = None) -> int:
    """Index of the chosen point, or -1 to pass."""
    rnd = rnd or random
    if g.passes >= 1:
        return -1
    best_i, best_s = -1, -1e9
    for i, v in enumerate(g.board):
        if v != 0:
            continue
        t = g.trial(i)
        if t is None:
            continue
        nbs = g.neighbours(i)
        if t.captures == 0 and all(g.board[nb] == g.turn for nb in nbs):      # own eye
            continue
        s = t.captures * 10.0 + min(t.liberties, 4)
        if t.liberties == 1:
            s -= 8
        if any(g.board[nb] != 0 for nb in nbs):
            s += 2
        r, c = divmod(i, g.n)
        if min(r, c, g.n - 1 - r, g.n - 1 - c) == 0:      # edges are weak early
            s -= 1.5
        s += rnd.random()
        if s > best_s:
            best_s, best_i = s, i
    return best_i
