"""Small alpha-beta chess engine (port of Vivia's ChessAI.kt): material + centre/advancement bonus, iterative
deepening under a time budget. No Qt."""
import time

import chess

MATE = 100_000
VALUE = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330, chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


class _Timeout(Exception):
    pass


def best(board: chess.Board, budget_s: float = 1.5, max_depth: int = 4) -> chess.Move | None:
    """Best move for the side to move on `board` (a private copy is searched); None if there is none."""
    b = board.copy()
    deadline = time.monotonic() + budget_s
    moves = _candidates(b)
    if not moves:
        return None
    choice = moves[0]
    for depth in range(1, max_depth + 1):
        try:
            alpha, depth_best = -MATE * 2, moves[0]
            for m in moves:
                b.push(m)
                score = -_search(b, depth - 1, -MATE * 2, -alpha, 1, deadline)
                b.pop()
                if score > alpha:
                    alpha, depth_best = score, m
            choice = depth_best
            moves = [choice] + [m for m in moves if m != choice]   # search the previous best first next time
            if alpha > MATE - 100:                                   # forced mate found
                break
        except _Timeout:        # b is a private copy, no need to unwind
            break
    return choice


def _candidates(b: chess.Board) -> list[chess.Move]:
    moves = [m for m in b.legal_moves if m.promotion in (None, chess.QUEEN)]
    moves.sort(key=lambda m: _order(b, m), reverse=True)
    return moves


def _order(b: chess.Board, m: chess.Move) -> int:
    victim = b.piece_type_at(m.to_square)
    s = 10 * VALUE[victim] - VALUE[b.piece_type_at(m.from_square)] // 10 if victim else 0
    return s + 800 if m.promotion else s


def _search(b: chess.Board, depth: int, alpha: int, beta: int, ply: int, deadline: float) -> int:
    if time.monotonic() > deadline:
        raise _Timeout
    if depth == 0:
        return _evaluate(b)
    moves = _candidates(b)
    if not moves:
        return -MATE + ply if b.is_check() else 0
    if b.halfmove_clock >= 100:
        return 0
    for m in moves:
        b.push(m)
        score = -_search(b, depth - 1, -beta, -alpha, ply + 1, deadline)
        b.pop()
        if score >= beta:
            return beta
        alpha = max(alpha, score)
    return alpha


def _evaluate(b: chess.Board) -> int:
    """Static score from the point of view of the side to move."""
    score = 0
    for sq, p in b.piece_map().items():
        white = p.color == chess.WHITE
        file, rank = sq % 8, sq // 8
        rel_rank = rank if white else 7 - rank
        centre = 3 - min(int(max(abs(file - 3.5), abs(rank - 3.5))), 3)     # 0..3
        v = VALUE[p.piece_type]
        if p.piece_type == chess.PAWN:
            v += rel_rank * 8 + centre * 4
        elif p.piece_type in (chess.KNIGHT, chess.BISHOP):
            v += centre * 8
        elif p.piece_type == chess.QUEEN:
            v += centre * 2
        score += v if white else -v
    return score if b.turn == chess.WHITE else -score
