"""Projected chess board, white at the bottom (port of Vivia's ChessView.kt). The fingertip is the only input: hold
still on a piece to lift it (it then follows the fingertip), hold still on a highlighted square to drop it."""
import math
import threading
import time

import chess
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen

from . import chess_ai, chess_game, ui
from .chess_game import ChessGame
from .pointer import Pointer
from .strings import tr
from .view import View

MIN_MOVE_S = 0.7
AUTO_LABELS = ("auto_off", "auto_plays_white", "auto_plays_black", "auto_plays_both")
STATUS_TEXT = {
    chess_game.WHITE_MOVE: "white_to_move", chess_game.BLACK_MOVE: "black_to_move",
    chess_game.WHITE_CHECK: "chess_white_check", chess_game.BLACK_CHECK: "chess_black_check",
    chess_game.WHITE_WINS: "chess_checkmate_white", chess_game.BLACK_WINS: "chess_checkmate_black",
    chess_game.DRAW: "draw"}
NOTICE_TEXT = {chess_game.ILLEGAL: "chess_illegal", chess_game.WRONG_SIDE: "chess_wrong_side"}
DWELL_S, DWELL_RADIUS = 0.2, 0.4
LIGHT, DARK = QColor("#EBD7B0"), QColor("#A9774F")
LAST, SELECTED = QColor(255, 235, 60, 110), QColor(0, 200, 120, 150)
TARGET = QColor(0, 150, 90, 190)
GLYPHS = {chess.KING: "♚", chess.QUEEN: "♛", chess.ROOK: "♜", chess.BISHOP: "♝", chess.KNIGHT: "♞", chess.PAWN: "♟"}
GLYPH_FONT = "Apple Symbols"      # has the solid chess glyphs as text (U+FE0E keeps the pawn from turning into an emoji)


class ChessView(View):
    title_key = "game_chess"
    hint_key = "hint_chess"

    def __init__(self, shell):
        super().__init__(shell)
        self.game = ChessGame()
        self._square = self._ox = self._oy = 0.0
        self._ptr = Pointer(DWELL_S)
        self._auto = 0              # sides the computer plays: bit 0 = White, bit 1 = Black (Auto button or left/right)
        self._thinking = False
        self._generation = 0
        self._answer = None         # (generation, move) left by the thinking thread for the UI thread
        self._auto_btn = self._side_panel = ui.rect(0, 0, 0, 0)
        self._glyphs: dict = {}     # (piece type, size) -> outline path centred on the origin

    def on_size_changed(self, w: float, h: float) -> None:
        f = ui.play_area(w, h)
        self._square = sq = f.height() / 8
        self._ox, self._oy = f.left(), f.top()
        self._ptr.radius = DWELL_RADIUS * sq
        bx = self._ox + 8 * sq + sq * 0.5
        self._side_panel = ui.rect(bx - sq * 0.25, self._oy, f.right(), self._oy + 8 * sq)
        self._auto_btn = ui.rect(bx, self._oy + sq * 2.1, self._side_panel.right() - sq * 0.25, self._oy + sq * 2.9)
        self._glyphs.clear()
        self._ptr.clear()
        self._ptr.rect(self._auto_btn, self._cycle_auto)
        self._ptr.area(lambda p: True, self._tap)

    def _tap(self, p) -> None:
        sq = self._square_at(p)
        if sq is not None:
            self.game.tap(sq)

    def new_game(self) -> None:
        self._generation += 1
        self.game.new_game()
        self._ptr.dwell.reset()
        self._maybe_auto_move()

    def primary(self) -> None:
        self.new_game()

    def step(self, delta: int) -> None:
        self._cycle_auto()

    def _cycle_auto(self) -> None:
        self._auto = (self._auto + 1) % 4
        self._ptr.dwell.reset()
        self._maybe_auto_move()

    def _maybe_auto_move(self) -> None:
        """If the side to move is computer-controlled, think on a worker thread; `_poll` then plays the move."""
        bit = 1 if self.game.white_to_move else 2
        if self._thinking or self.game.game_over or not self._auto & bit:
            return
        self._thinking = True
        gen, snapshot = self._generation, self.game.board.copy()

        def think() -> None:
            t0 = time.monotonic()
            m = chess_ai.best(snapshot)
            time.sleep(max(MIN_MOVE_S - (time.monotonic() - t0), 0.0))
            self._answer = (gen, m)

        threading.Thread(target=think, daemon=True).start()

    def _poll(self) -> None:
        """UI thread: take the thinking thread's answer, if it has one."""
        answer, self._answer = self._answer, None
        if answer is not None:
            self._thinking = False
            gen, m = answer
            if gen == self._generation and m is not None and not self.game.game_over:
                self.game.play(m)
        self._maybe_auto_move()

    def update(self, p, t: float) -> None:
        self._poll()
        self._ptr.update(p, self.width, self.height, t)

    def _square_at(self, p) -> int | None:
        col = math.floor((p[0] - self._ox) / self._square)
        row = math.floor((p[1] - self._oy) / self._square)
        return chess_game.square(col, 7 - row) if 0 <= col <= 7 and 0 <= row <= 7 else None

    def _rect(self, sq: int) -> QRectF:
        left, top = self._ox + (sq % 8) * self._square, self._oy + (7 - sq // 8) * self._square
        return QRectF(left, top, self._square, self._square)

    def draw(self, p: QPainter) -> None:
        self._poll()
        p.fillRect(ui.rect(0, 0, self.width, self.height), ui.BACKGROUND)
        s = self._square
        if s == 0:
            return
        g, held = self.game, self.game.held
        for sq in range(64):
            r = self._rect(sq)
            p.fillRect(r, DARK if (sq % 8 + sq // 8) % 2 == 0 else LIGHT)
            if g.last_move is not None and sq in g.last_move:
                p.fillRect(r, LAST)
            if sq == held:
                p.fillRect(r, SELECTED)
            if sq in g.targets:
                if g.piece_at(sq) is None:
                    ui.fill(p, TARGET)
                    p.drawEllipse(r.center(), s * 0.16, s * 0.16)
                else:
                    ui.stroke(p, TARGET, s * 0.08)
                    p.drawEllipse(r.center(), s * 0.44, s * 0.44)
        cursor, dwell = self._ptr.cursor, self._ptr.dwell
        for sq, piece in g.board.piece_map().items():
            c = self._rect(sq).center()
            self._draw_piece(p, piece, c.x(), c.y(), 0.45 if sq == held and cursor is not None else 1.0)   # ghost left behind
        if cursor is not None:
            if held is not None:
                self._draw_piece(p, g.piece_at(held), cursor[0], cursor[1] - s * 0.25, 1.15)     # carried piece
            sq = self._square_at(dwell.anchor) if dwell.anchor is not None and dwell.progress > 0 else None
            if sq is not None:
                c = self._rect(sq).center()
                ui.stroke(p, "#00E676", s * 0.07)
                ui.arc(p, ui.rect(c.x() - s * 0.42, c.y() - s * 0.42, c.x() + s * 0.42, c.y() + s * 0.42),
                       -90, 360 * dwell.progress)
            self._ptr.draw_cursor(p)
        self._draw_side_panel(p)

    def _glyph(self, piece_type: int, scale: float) -> QPainterPath:
        key = (piece_type, scale)
        path = self._glyphs.get(key)
        if path is None:
            font = QFont(GLYPH_FONT)
            font.setPixelSize(max(int(self._square * 0.82 * scale), 1))
            path = QPainterPath()
            path.addText(0, 0, font, GLYPHS[piece_type] + "︎")
            c = path.boundingRect().center()
            path.translate(-c.x(), -c.y())
            self._glyphs[key] = path
        return path

    def _draw_piece(self, p: QPainter, piece: chess.Piece, cx: float, cy: float, scale: float) -> None:
        white = piece.color == chess.WHITE
        pen = QPen(QColor("#202020" if white else "#F0F0F0"), self._square * 0.05)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(QColor("#FFFFFF" if white else "#151515"))
        p.save()
        p.translate(cx, cy)
        path = self._glyph(piece.piece_type, scale)
        p.drawPath(path)
        p.setPen(Qt.NoPen)          # the fill again on top, so the outline only grows outwards like Android's stroke + fill
        p.drawPath(path)
        p.restore()

    def _draw_side_panel(self, p: QPainter) -> None:
        s, oy = self._square, self._oy
        ui.panel(p, self._side_panel)
        x = self._ox + 8 * s + s * 0.5
        ui.text(p, tr(STATUS_TEXT[self.game.status]), x, oy + s, s * 0.28, align="left")
        ui.button(p, self._auto_btn, tr(AUTO_LABELS[self._auto]) + ("…" if self._thinking else ""), self._ptr.cursor,
                  self._ptr.dwell, active=self._auto != 0)
        if self.game.notice in NOTICE_TEXT:
            ui.text(p, tr(NOTICE_TEXT[self.game.notice]), x, oy + s * 1.6, s * 0.26, "#FFB300", align="left")
        for k, key in enumerate(("chess_help_lift", "chess_help_drop", "chess_help_new", "chess_help_auto")):
            ui.text(p, tr(key), x, oy + s * (6.3 + 0.45 * k), s * 0.26, "#B0FFFFFF", align="left")
