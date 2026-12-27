"""بات شطرنج روی python-chess: آسان، متوسط، سخت.

تاکتیک‌ها (چنگال، آچمز، قربانی، مات) از جست‌وجوی آلفا-بتا به دست می‌آیند؛
اصول بازی (مرکز، توسعه، قلعه، ساختار پیاده) در تابع ارزیابی هستند.
"""
import random
import time

import chess

LEVELS = {"easy": "آسان", "medium": "متوسط", "hard": "سخت"}
VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
          chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}
MATE = 100000
INF = MATE * 2

# چند شروع بازی معروف؛ سطح متوسط و سخت در ابتدای بازی از این‌ها پیروی می‌کنند
OPENINGS = [line.split() for line in (
    "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 c2c3 g8f6 d2d3 d7d6 e1g1 e8g8",  # ایتالیایی
    "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7 f1e1 b7b5 a4b3 d7d6",  # روی لوپز
    "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6",  # سیسیلی
    "e2e4 e7e6 d2d4 d7d5 b1c3 g8f6 c1g5 f8e7",  # فرانسوی
    "e2e4 c7c6 d2d4 d7d5 b1c3 d5e4 c3e4 c8f5",  # کاروکان
    "d2d4 d7d5 c2c4 e7e6 b1c3 g8f6 c1g5 f8e7 e2e3 e8g8 g1f3",  # گامبی وزیر
    "d2d4 g8f6 c2c4 g7g6 b1c3 f8g7 e2e4 d7d6 g1f3 e8g8 f1e2 e7e5 e1g1",  # هندی شاه
    "g1f3 d7d5 g2g3 g8f6 f1g2 e7e6 e1g1 f8e7",  # رتی
)]


def evaluate(board):
    """امتیاز از دید طرفی که نوبت اوست."""
    pieces = board.piece_map().items()
    heavy = sum(VALUES[p.piece_type] for _, p in pieces if p.piece_type != chess.PAWN)
    endgame = heavy <= 2600
    pawns = {chess.WHITE: [[] for _ in range(8)], chess.BLACK: [[] for _ in range(8)]}
    for sq, p in pieces:
        if p.piece_type == chess.PAWN:
            pawns[p.color][chess.square_file(sq)].append(chess.square_rank(sq))

    score = {chess.WHITE: 0, chess.BLACK: 0}
    bishops = {chess.WHITE: 0, chess.BLACK: 0}
    for sq, p in pieces:
        color, kind = p.color, p.piece_type
        file, rank = chess.square_file(sq), chess.square_rank(sq)
        forward = 1 if color == chess.WHITE else -1
        rel = rank if color == chess.WHITE else 7 - rank  # از دید صاحب مهره
        center = 7 - int(abs(rank - 3.5) + abs(file - 3.5))  # 0 تا 6
        value = VALUES[kind]
        own, enemy = pawns[color], pawns[not color]
        if kind == chess.PAWN:
            value += (rel - 1) * (10 if endgame else 4) + (center * 4 if 2 <= file <= 5 else 0)
            if len(own[file]) > 1:
                value -= 12  # پیاده‌ی دوبله
            near = [f for f in (file - 1, file + 1) if 0 <= f < 8]
            if not any(own[f] for f in near):
                value -= 12  # پیاده‌ی منزوی
            if not any((r - rank) * forward > 0 for f in near + [file] for r in enemy[f]):
                value += rel * rel * (6 if endgame else 3)  # پیاده‌ی رونده
        elif kind in (chess.KNIGHT, chess.BISHOP):
            value += center * 8 - (18 if rel == 0 and not endgame else 0)
            bishops[color] += kind == chess.BISHOP
        elif kind == chess.ROOK:
            if not own[file]:
                value += 25 if not enemy[file] else 12  # ستون باز
            if rel == 6:
                value += 20
        elif kind == chess.QUEEN:
            value += center * 2
        else:  # شاه
            if endgame:
                value += center * 10
            else:
                if rel == 0 and file in (1, 2, 6):
                    value += 50  # شاه قلعه‌رفته
                elif not board.has_castling_rights(color):
                    value -= 30
                value -= rel * 25
                shield = sum(1 for f in (file - 1, file, file + 1) if 0 <= f < 8
                             and any(1 <= (r - rank) * forward <= 2 for r in own[f]))
                value += shield * 12
        score[color] += value
    for color in score:
        if bishops[color] >= 2:
            score[color] += 35  # جفت فیل
    total = score[chess.WHITE] - score[chess.BLACK]
    return total if board.turn == chess.WHITE else -total


class _Timeout(Exception):
    pass


def _weight(board, move):
    """ترتیب حرکت‌ها: گرفتن مهره‌ی ارزشمند با مهره‌ی ارزان اول."""
    weight = 800 if move.promotion == chess.QUEEN else 0
    if board.is_capture(move):
        victim = board.piece_type_at(move.to_square) or chess.PAWN  # آن‌پاسان
        weight += 1000 + 10 * VALUES[victim] - VALUES[board.piece_type_at(move.from_square)] // 10
    return weight


class Search:
    def __init__(self, seconds):
        self.deadline = time.monotonic() + seconds
        self.table = {}
        self.killers = {}

    def ordered(self, board, moves, first=None, ply=0):
        killers = self.killers.get(ply, ())
        return sorted(moves, reverse=True, key=lambda m: (
            m == first, _weight(board, m), m in killers))

    def quiesce(self, board, alpha, beta, depth=6):
        """ادامه‌ی تعویض‌ها تا وضعیت آرام شود."""
        if time.monotonic() > self.deadline:
            raise _Timeout
        score = evaluate(board)
        if score >= beta or depth == 0:
            return score
        alpha = max(alpha, score)
        for move in self.ordered(board, board.generate_legal_captures()):
            board.push(move)
            value = -self.quiesce(board, -beta, -alpha, depth - 1)
            board.pop()
            if value >= beta:
                return value
            alpha = max(alpha, value)
        return alpha

    def negamax(self, board, depth, alpha, beta, ply):
        if time.monotonic() > self.deadline:
            raise _Timeout
        if board.halfmove_clock >= 100 or board.is_insufficient_material() or board.is_repetition(2):
            if not board.is_checkmate():
                return 0
        if board.is_check() and ply < 12:
            depth += 1  # کیش را عمیق‌تر ببین
        if depth <= 0:
            return self.quiesce(board, alpha, beta)

        key = board._transposition_key()
        entry = self.table.get(key)
        best_first = None
        if entry:
            e_depth, e_value, e_flag, best_first = entry
            if e_depth >= depth and abs(e_value) < MATE // 2:
                if (e_flag == 0 or (e_flag > 0 and e_value >= beta)
                        or (e_flag < 0 and e_value <= alpha)):
                    return e_value

        start, best, best_move = alpha, -INF, None
        for move in self.ordered(board, board.legal_moves, best_first, ply):
            quiet = not board.is_capture(move)
            board.push(move)
            value = -self.negamax(board, depth - 1, -beta, -alpha, ply + 1)
            board.pop()
            if value > best:
                best, best_move = value, move
            alpha = max(alpha, value)
            if alpha >= beta:
                if quiet:
                    self.killers[ply] = (move,) + self.killers.get(ply, ())[:1]
                break
        if best_move is None:  # حرکتی نیست: مات یا پات
            return -MATE + ply if board.is_check() else 0
        flag = 1 if best >= beta else -1 if best <= start else 0
        self.table[key] = (depth, best, flag, best_move)
        return best


def best_move(board, max_depth, seconds, noise=0):
    moves = list(board.legal_moves)
    if not moves:
        return None
    random.shuffle(moves)
    search = Search(seconds)
    moves = search.ordered(board, moves)
    best = moves[0]
    for depth in range(1, max_depth + 1):
        work = board.copy()  # اگر زمان تمام شود، صفحه‌ی اصلی دست نمی‌خورد
        scores, alpha = [], -INF
        try:
            for move in moves:
                work.push(move)
                floor = -INF if noise else alpha
                value = -search.negamax(work, depth - 1, -INF, -floor, 1)
                work.pop()
                alpha = max(alpha, value)
                scores.append((value + random.randint(-noise, noise), move))
        except _Timeout:
            break
        scores.sort(key=lambda x: x[0], reverse=True)
        best = scores[0][1]
        moves = [m for _, m in scores]
        if scores[0][0] > MATE // 2:
            break  # مات پیدا شد
    return best


def book_move(board):
    played = [m.uci() for m in board.move_stack]
    options = [line[len(played)] for line in OPENINGS
               if len(line) > len(played) and line[:len(played)] == played]
    if not options:
        return None
    move = chess.Move.from_uci(random.choice(options))
    return move if move in board.legal_moves else None


def hint(board):
    """پیشنهاد بهترین حرکت، مستقل از سطح بات."""
    return book_move(board) or best_move(board, 8, 3.0)


def choose(board, level):
    if level == "easy":
        if random.random() < 0.4:
            return random.choice(list(board.legal_moves))
        return best_move(board, 1, 1.0, noise=80)
    if level == "medium":
        return book_move(board) or best_move(board, 2, 3.0, noise=20)
    return book_move(board) or best_move(board, 8, 6.0)
