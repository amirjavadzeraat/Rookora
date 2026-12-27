"""لایه‌ی نازک روی python-chess برای نیازهای برنامه."""
import chess

REASONS = {
    "CHECKMATE": "کیش و مات",
    "STALEMATE": "پات",
    "INSUFFICIENT_MATERIAL": "مهره‌ی کافی برای مات نیست",
    "SEVENTYFIVE_MOVES": "قانون ۷۵ حرکت",
    "FIVEFOLD_REPETITION": "تکرار پنج‌باره",
}


def squares(board):
    """۶۴ خانه از a8 تا h1؛ حرف بزرگ سفید، کوچک سیاه."""
    pieces = (board.piece_at(chess.square_mirror(i)) for i in range(64))
    return [p.symbol() if p else "" for p in pieces]


def turn(board):
    return "w" if board.turn == chess.WHITE else "b"


def parse(board, uci):
    """حرکت قانونی یا None."""
    if not isinstance(uci, str):
        return None
    try:
        move = board.parse_uci(uci)
    except ValueError:
        return None
    return move if move in board.legal_moves else None  # حرکت تهی 0000 رد می‌شود


def outcome(board):
    """(نتیجه، دلیل) یا None اگر بازی ادامه دارد."""
    end = board.outcome()
    if end:
        return end.result(), REASONS.get(end.termination.name, "پایان بازی")
    if board.halfmove_clock >= 100:
        return "1/2-1/2", "قانون ۵۰ حرکت"
    if board.is_repetition(3):
        return "1/2-1/2", "تکرار سه‌باره"
    return None
