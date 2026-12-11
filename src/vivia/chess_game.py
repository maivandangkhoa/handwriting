"""Chess interaction by taps (port of Vivia's ChessGame.kt): tap a piece of the side to move to lift it, tap a
highlighted square to drop it. Squares are 0..63 with a1 = 0, b1 = 1 … h8 = 63 (file = i % 8, rank = i // 8).
Rules come from python-chess. No Qt."""
import chess

# Game state for the side panel; the view turns it into text in the user's language.
WHITE_MOVE, BLACK_MOVE, WHITE_CHECK, BLACK_CHECK, WHITE_WINS, BLACK_WINS, DRAW = range(7)
# Feedback for a rejected tap.
NONE, ILLEGAL, WRONG_SIDE = range(3)


def square(file: int, rank: int) -> int:
    return rank * 8 + file


def is_draw(board: chess.Board) -> bool:
    return (board.is_stalemate() or board.is_insufficient_material() or board.halfmove_clock >= 100
            or board.is_repetition(3))


class ChessGame:
    def __init__(self):
        self.new_game()

    def new_game(self) -> None:
        self.board = chess.Board()
        self.held: int | None = None
        self.targets: set[int] = set()
        self.last_move: tuple[int, int] | None = None
        self.notice = NONE

    @property
    def white_to_move(self) -> bool:
        return self.board.turn == chess.WHITE

    @property
    def game_over(self) -> bool:
        return self.board.is_checkmate() or is_draw(self.board)

    def piece_at(self, sq: int) -> chess.Piece | None:
        return self.board.piece_at(sq)

    def tap(self, sq: int) -> None:
        if self.game_over:
            return
        h = self.held
        if h is not None:
            if sq == h:
                self._deselect()
                return
            if sq in self.targets:
                self._move(h, sq)
                return
        piece = self.piece_at(sq)
        if piece is not None and piece.color == self.board.turn:
            self.held = sq
            self.targets = {m.to_square for m in self.board.legal_moves if m.from_square == sq}
            self.notice = NONE
        else:
            self.notice = ILLEGAL if h is not None else WRONG_SIDE if piece is not None else NONE
            self._deselect()

    def _deselect(self) -> None:
        self.held, self.targets = None, set()

    def _move(self, src: int, dst: int) -> None:
        self._deselect()
        # A pawn reaching the last rank always promotes to a queen.
        m = next((m for m in self.board.legal_moves if m.from_square == src and m.to_square == dst
                  and m.promotion in (None, chess.QUEEN)), None)
        if m is None:
            self.notice = ILLEGAL
            return
        self.play(m)

    def play(self, m: chess.Move) -> None:
        """Plays a legal move (used by the tap path and by the computer player)."""
        self._deselect()
        self.board.push(m)
        self.last_move = (m.from_square, m.to_square)
        self.notice = NONE

    @property
    def status(self) -> int:
        white = self.white_to_move
        if self.board.is_checkmate():
            return BLACK_WINS if white else WHITE_WINS
        if is_draw(self.board):
            return DRAW
        if self.board.is_check():
            return WHITE_CHECK if white else BLACK_CHECK
        return WHITE_MOVE if white else BLACK_MOVE
