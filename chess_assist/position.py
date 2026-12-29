"""Editable board state. Side to move changes only when the user switches it."""

from __future__ import annotations

import chess


START_PLACEMENT = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"


class Position:
    def __init__(self, placement=START_PLACEMENT, side="w"):
        self.placement = placement
        self.side = "b" if side == "b" else "w"
        self.selected = None
        self.brush = "P"

    def set_side(self, side):
        self.side = "b" if side == "b" else "w"

    def toggle_side(self):
        self.side = "b" if self.side == "w" else "w"
        return self.side

    def set_placement(self, placement):
        self.placement = placement

    def piece_at(self, square_name):
        board = chess.Board(self.fen())
        piece = board.piece_at(chess.parse_square(square_name))
        return piece.symbol() if piece else ""

    def set_square(self, square_name, symbol):
        board = chess.Board(None)
        board.set_board_fen(self.placement)
        square = chess.parse_square(square_name)
        if not symbol:
            board.remove_piece_at(square)
        else:
            board.set_piece_at(square, chess.Piece.from_symbol(symbol))
        self.placement = board.board_fen()

    def fen(self):
        board = chess.Board(None)
        board.set_board_fen(self.placement)
        board.turn = chess.WHITE if self.side == "w" else chess.BLACK
        # Castling is kept only while the king and rook are still at home.
        rights = ""
        if board.piece_at(chess.E1) == chess.Piece.from_symbol("K"):
            if board.piece_at(chess.H1) == chess.Piece.from_symbol("R"):
                rights += "K"
            if board.piece_at(chess.A1) == chess.Piece.from_symbol("R"):
                rights += "Q"
        if board.piece_at(chess.E8) == chess.Piece.from_symbol("k"):
            if board.piece_at(chess.H8) == chess.Piece.from_symbol("r"):
                rights += "k"
            if board.piece_at(chess.A8) == chess.Piece.from_symbol("r"):
                rights += "q"
        board.set_castling_fen(rights or "-")
        board.ep_square = None
        return board.fen()
