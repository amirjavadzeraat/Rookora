"""شطرنج آنلاین با Flask + Flask-SocketIO + Flask-SQLAlchemy."""
import os
import random
import re
import secrets
import threading
from functools import wraps
from pathlib import Path

import chess
from markupsafe import Markup
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from flask_socketio import SocketIO, emit, join_room
from werkzeug.security import check_password_hash, generate_password_hash

import bot
import rules
from models import Challenge, ChatMessage, Game, Move, PrivateMessage, User, db

BASE = Path(__file__).resolve().parent
(BASE / "instance").mkdir(exist_ok=True)


def secret_key():
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = BASE / "instance" / "secret_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text()


app = Flask(__name__)
app.config.update(
    SECRET_KEY=secret_key(),
    SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", f"sqlite:///{BASE / 'instance' / 'chess.db'}"),
    SESSION_COOKIE_SAMESITE="Lax",
)
db.init_app(app)
socketio = SocketIO(app, async_mode="threading")
# آیکون‌های Fluent از templates/icons.svg
app.jinja_env.globals["icon"] = lambda name: Markup('<svg class="fi" aria-hidden="true"><use href="#i-{}"/></svg>').format(name)

lock = threading.RLock()  # برای جلوگیری از حرکت یا پیوستن هم‌زمان
watchers = {}  # sid -> (user_id, game_id)


# ---------- ابزارها ----------
@app.before_request
def load_user():
    uid = session.get("uid")
    g.user = db.session.get(User, uid) if uid else None


@app.context_processor
def inject():
    local_io = (BASE / "static" / "socket.io.min.js").exists()
    unread = pending = 0
    if g.get("user"):
        unread = len(db.session.scalars(db.select(PrivateMessage).where(
            PrivateMessage.recipient_id == g.user.id, PrivateMessage.read.is_(False))).all())
        pending = len(db.session.scalars(db.select(Challenge).where(
            Challenge.recipient_id == g.user.id, Challenge.status == "pending")).all())
    return {"me": g.get("user"), "unread": unread, "pending": pending, "levels": bot.LEVELS,
            "local_io": local_io}


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not g.user:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


def name_of(user_id, game=None):
    if user_id:
        user = db.session.get(User, user_id)
        return {"id": user.id, "name": user.username, "rating": user.rating}
    if game is not None and game.bot_level:
        return {"id": None, "name": f"بات {bot.LEVELS[game.bot_level]}", "rating": None}
    return {"id": None, "name": "در انتظار حریف…", "rating": None}


def moves_of(game):
    return db.session.scalars(db.select(Move).where(Move.game_id == game.id).order_by(Move.ply)).all()


def board_of(moves):
    board = chess.Board()
    for m in moves:
        board.push_uci(m.uci)
    return board


def game_state(game):
    moves = moves_of(game)
    board = board_of(moves)
    legal = [m.uci() for m in board.legal_moves] if game.status == "active" else []
    return {
        "id": game.id, "status": game.status, "result": game.result, "reason": game.reason,
        "board": rules.squares(board), "turn": rules.turn(board), "check": board.is_check(), "legal": legal,
        "white": name_of(game.white_id, game), "black": name_of(game.black_id, game),
        "moves": [m.san for m in moves], "ucis": [m.uci for m in moves], "fens": [m.fen for m in moves],
        "level": game.bot_level,
        "past": past_legal(moves) if game.bot_level and game.status == "active" else [],
        "draw_offer_by": game.draw_offer_by, "bot": bool(game.bot_level),
    }


def past_legal(moves):
    """حرکت‌های قانونی هر وضعیت قبلی (برای ادامه دادن از آنجا در بازی با بات)."""
    board, past = chess.Board(), []
    for m in moves:
        past.append([x.uci() for x in board.legal_moves])
        board.push_uci(m.uci)
    return past


def broadcast(game):
    socketio.emit("state", game_state(game), to=f"game:{game.id}")


def notify(user_id, text, link, go=False):
    socketio.emit("notify", {"text": text, "link": link, "go": go}, to=f"user:{user_id}")


def new_game(kind, white_id=None, black_id=None, bot_level=None, status="waiting"):
    game = Game(code=secrets.token_hex(3).upper(), kind=kind, white_id=white_id,
                black_id=black_id, bot_level=bot_level, status=status)
    db.session.add(game)
    db.session.commit()
    return game


def random_sides(user_id, other_id=None):
    return (user_id, other_id) if random.random() < 0.5 else (other_id, user_id)


def join_game_as(game, user_id):
    if game.white_id is None:
        game.white_id = user_id
    else:
        game.black_id = user_id
    game.status = "active"
    db.session.commit()
    broadcast(game)


def to_game(game):
    return redirect(url_for("game_page", game_id=game.id))


def finish(game, result, reason):
    """پایان بازی و به‌روزرسانی رتبه (فقط بازی انسان با انسان، به روش Elo)."""
    game.status, game.result, game.reason, game.draw_offer_by = "over", result, reason, None
    if not game.bot_level:
        white, black = db.session.get(User, game.white_id), db.session.get(User, game.black_id)
        score = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}[result]
        expected = 1 / (1 + 10 ** ((black.rating - white.rating) / 400))
        delta = round(32 * (score - expected))
        white.rating += delta
        black.rating -= delta
        if score == 0.5:
            white.draws += 1
            black.draws += 1
        else:
            winner, loser = (white, black) if score == 1 else (black, white)
            winner.wins += 1
            loser.losses += 1
    db.session.commit()


def apply_move(game, board, move, ply):
    san, uci = board.san(move), move.uci()
    board.push(move)
    db.session.add(Move(game_id=game.id, ply=ply, uci=uci, san=san, fen=board.fen()))
    game.draw_offer_by = None
    outcome = rules.outcome(board)
    if outcome:
        finish(game, *outcome)
    else:
        db.session.commit()
    broadcast(game)


def bot_turn(game_id):
    """در پس‌زمینه اجرا می‌شود؛ محاسبه بیرون از قفل انجام می‌شود."""
    with app.app_context():
        with lock:
            game = db.session.get(Game, game_id)
            if not game or game.status != "active" or not game.bot_level:
                return
            moves = moves_of(game)
            board = board_of(moves)
            bot_color = "w" if game.white_id is None else "b"
            if rules.turn(board) != bot_color:
                return
            level = game.bot_level
        socketio.sleep(0.3)
        move = bot.choose(board, level)
        with lock:
            db.session.rollback()  # داده‌ی تازه از پایگاه داده
            game = db.session.get(Game, game_id)
            # اگر بازیکن در این فاصله به عقب برگشته باشد، حرکت کنار گذاشته می‌شود
            if game.status == "active" and [m.uci for m in moves_of(game)] == [m.uci for m in moves]:
                apply_move(game, board, move, len(moves) + 1)


# ---------- صفحه‌ها ----------
USERNAME = re.compile(r"[\w.\-]{3,20}")


def sign_in(user):
    session.clear()
    session["uid"] = user.id
    session.permanent = True
    return redirect(url_for("lobby"))


@app.route("/login", methods=["GET", "POST"])
def login():
    mode = "register" if request.values.get("mode") == "register" else "login"
    username, error = "", None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = db.session.scalar(db.select(User).where(User.username == username))
        if mode == "login":
            if user and check_password_hash(user.password_hash, password):
                return sign_in(user)
            error = "نام کاربری یا رمز عبور نادرست است. اگر حساب ندارید، «ثبت‌نام» را بزنید."
        elif not USERNAME.fullmatch(username):
            error = "نام کاربری باید ۳ تا ۲۰ نویسه باشد و فاصله نداشته باشد."
        elif len(password) < 6:
            error = "رمز عبور باید حداقل ۶ نویسه باشد."
        elif user:
            error = "این نام کاربری قبلاً گرفته شده است."
        else:
            # pbkdf2 روی همه‌ی نصب‌های پایتون موجود است (scrypt نه)
            user = User(username=username,
                        password_hash=generate_password_hash(password, method="pbkdf2:sha256"))
            db.session.add(user)
            db.session.commit()
            flash("حساب شما ساخته شد. خوش آمدید!")
            return sign_in(user)
    return render_template("login.html", mode=mode, username=username, error=error)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def lobby():
    uid = g.user.id
    games = db.session.scalars(db.select(Game).where(
        (Game.white_id == uid) | (Game.black_id == uid), Game.status != "over"
    ).order_by(Game.id.desc()).limit(10)).all()
    rows = [(game, name_of(game.black_id if game.white_id == uid else game.white_id, game)) for game in games]
    return render_template("lobby.html", games=rows)


@app.post("/room/create")
@login_required
def create_room():
    white, black = random_sides(g.user.id)
    return to_game(new_game("room", white, black))


@app.post("/room/join")
@login_required
def join_by_code():
    code = request.form.get("code", "").strip().upper()
    with lock:
        game = db.session.scalar(db.select(Game).where(Game.code == code))
        if not game:
            flash("اتاقی با این کد پیدا نشد.")
        elif g.user.id in (game.white_id, game.black_id):
            return to_game(game)
        elif game.status != "waiting":
            flash("این اتاق پر است.")
        else:
            join_game_as(game, g.user.id)
            return to_game(game)
    return redirect(url_for("lobby"))


@app.route("/join/<code>", methods=["GET"])
@login_required
def invite(code):
    game = db.session.scalar(db.select(Game).where(Game.code == code.upper())) or abort(404)
    if g.user.id in (game.white_id, game.black_id):
        return to_game(game)
    return render_template("invite.html", game=game, host=name_of(game.white_id or game.black_id))


@app.post("/game/<int:game_id>/cancel")
@login_required
def cancel_game(game_id):
    with lock:
        game = db.session.get(Game, game_id) or abort(404)
        if g.user.id not in (game.white_id, game.black_id):
            abort(403)
        if game.status == "waiting":
            db.session.delete(game)
            db.session.commit()
    return redirect(url_for("lobby"))


@app.route("/player/<int:user_id>")
@login_required
def profile(user_id):
    user = db.session.get(User, user_id) or abort(404)
    games = db.session.scalars(db.select(Game).where(
        (Game.white_id == user.id) | (Game.black_id == user.id), Game.status == "over"
    ).order_by(Game.id.desc()).limit(30)).all()
    history = []
    for game in games:
        white = game.white_id == user.id
        if game.result == "1/2-1/2":
            outcome = "draw"
        else:
            outcome = "win" if (game.result == "1-0") == white else "loss"
        history.append({"id": game.id, "outcome": outcome, "reason": game.reason,
                        "color": "w" if white else "b",
                        "opponent": name_of(game.black_id if white else game.white_id, game),
                        "mine": g.user.id in (game.white_id, game.black_id)})
    return render_template("profile.html", user=user, history=history)


@app.post("/random")
@login_required
def random_match():
    with lock:
        waiting = db.session.scalars(db.select(Game).where(
            Game.kind == "random", Game.status == "waiting").order_by(Game.id)).all()
        online = set(watchers.values())
        for game in waiting:
            owner = game.white_id or game.black_id
            if owner == g.user.id:
                return to_game(game)
            if (owner, game.id) in online:  # فقط کسی که هنوز منتظر است
                join_game_as(game, g.user.id)
                return to_game(game)
        white, black = random_sides(g.user.id)
        return to_game(new_game("random", white, black))


@app.post("/bot")
@login_required
def play_bot():
    level = request.form.get("level")
    color = request.form.get("color")
    if level not in bot.LEVELS:
        abort(400)
    if color not in ("w", "b"):
        color = random.choice("wb")
    white, black = (g.user.id, None) if color == "w" else (None, g.user.id)
    return to_game(new_game("bot", white, black, bot_level=level, status="active"))


@app.route("/game/<int:game_id>")
@login_required
def game_page(game_id):
    game = db.session.get(Game, game_id) or abort(404)
    if g.user.id not in (game.white_id, game.black_id):
        abort(403)
    chats = db.session.scalars(db.select(ChatMessage).where(
        ChatMessage.game_id == game.id).order_by(ChatMessage.id)).all()
    history = [{"user": name_of(c.user_id)["name"], "text": c.text} for c in chats]
    return render_template("game.html", game=game, state=game_state(game), chats=history)


@app.route("/leaderboard")
@login_required
def leaderboard():
    users = db.session.scalars(db.select(User).order_by(User.rating.desc(), User.id).limit(100)).all()
    return render_template("leaderboard.html", users=users)


@app.post("/challenge/<int:user_id>")
@login_required
def send_challenge(user_id):
    target = db.session.get(User, user_id) or abort(404)
    if target.id == g.user.id:
        abort(400)
    with lock:
        existing = db.session.scalar(db.select(Challenge).where(
            Challenge.sender_id == g.user.id, Challenge.recipient_id == target.id,
            Challenge.status == "pending"))
        if existing:
            flash("درخواست قبلی شما هنوز بی‌پاسخ است.")
        else:
            db.session.add(Challenge(sender_id=g.user.id, recipient_id=target.id))
            db.session.commit()
            notify(target.id, f"{g.user.username} شما را به بازی دعوت کرد", url_for("inbox"))
            flash("درخواست بازی ارسال شد.")
    return redirect(url_for("leaderboard"))


@app.post("/challenge/<int:challenge_id>/<any(accept, decline):action>")
@login_required
def answer_challenge(challenge_id, action):
    with lock:
        ch = db.session.get(Challenge, challenge_id) or abort(404)
        if ch.recipient_id != g.user.id:
            abort(403)
        if ch.status != "pending":
            return redirect(url_for("inbox"))
        ch.status = "accepted" if action == "accept" else "declined"
        db.session.commit()
        if action == "decline":
            notify(ch.sender_id, f"{g.user.username} درخواست شما را رد کرد", url_for("inbox"))
            return redirect(url_for("inbox"))
        white, black = random_sides(ch.sender_id, g.user.id)
        game = new_game("challenge", white, black, status="active")
        notify(ch.sender_id, f"{g.user.username} درخواست شما را پذیرفت",
               url_for("game_page", game_id=game.id), go=True)
    return to_game(game)


def my_messages(uid):
    return db.session.scalars(db.select(PrivateMessage).where(
        (PrivateMessage.recipient_id == uid) | (PrivateMessage.sender_id == uid)
    ).order_by(PrivateMessage.id.desc()).limit(300)).all()


@app.route("/messages")
@login_required
def inbox():
    uid = g.user.id
    challenges = db.session.scalars(db.select(Challenge).where(
        Challenge.recipient_id == uid, Challenge.status == "pending").order_by(Challenge.id.desc())).all()
    threads = {}
    for m in my_messages(uid):
        other = m.sender_id if m.recipient_id == uid else m.recipient_id
        thread = threads.setdefault(other, {"user": name_of(other), "last": m.text, "unread": 0})
        thread["unread"] += m.recipient_id == uid and not m.read
    names = {c.sender_id: name_of(c.sender_id) for c in challenges}
    return render_template("messages.html", challenges=challenges, names=names,
                           threads=list(threads.values()))


@app.route("/messages/<int:user_id>", methods=["GET", "POST"])
@login_required
def compose(user_id):
    target = db.session.get(User, user_id) or abort(404)
    if target.id == g.user.id:
        abort(400)
    if request.method == "POST":
        text = request.form.get("text", "").strip()[:500]
        if text:
            db.session.add(PrivateMessage(sender_id=g.user.id, recipient_id=target.id, text=text))
            db.session.commit()
            socketio.emit("pm", {"from": g.user.id, "text": text}, to=f"user:{target.id}")
            notify(target.id, f"پیام جدید از {g.user.username}", url_for("compose", user_id=g.user.id))
        return redirect(url_for("compose", user_id=target.id))
    messages = [m for m in my_messages(g.user.id) if target.id in (m.sender_id, m.recipient_id)]
    messages.reverse()
    for m in messages:
        if m.recipient_id == g.user.id:
            m.read = True
    db.session.commit()
    return render_template("compose.html", target=target, messages=messages)


@socketio.on("pm_read")
def on_pm_read(data):
    user = socket_user()
    if not user or not isinstance(data, dict):
        return
    for m in db.session.scalars(db.select(PrivateMessage).where(
            PrivateMessage.recipient_id == user.id, PrivateMessage.sender_id == data.get("from"),
            PrivateMessage.read.is_(False))).all():
        m.read = True
    db.session.commit()


# ---------- رویدادهای بلادرنگ ----------
def socket_user():
    uid = session.get("uid")
    return db.session.get(User, uid) if uid else None


def socket_game(data):
    """(کاربر، بازی) فقط اگر کاربر بازیکن همان بازی باشد."""
    user = socket_user()
    if not user or not isinstance(data, dict) or not isinstance(data.get("game_id"), int):
        return None, None
    game = db.session.get(Game, data["game_id"])
    if not game or user.id not in (game.white_id, game.black_id):
        return None, None
    return user, game


@socketio.on("connect")
def on_connect():
    user = socket_user()
    if not user:
        return False
    join_room(f"user:{user.id}")


@socketio.on("disconnect")
def on_disconnect(*args):
    watchers.pop(request.sid, None)


@socketio.on("join_game")
def on_join_game(data):
    user, game = socket_game(data)
    if not game:
        return
    join_room(f"game:{game.id}")
    watchers[request.sid] = (user.id, game.id)
    emit("state", game_state(game))
    if game.bot_level and game.status == "active":
        socketio.start_background_task(bot_turn, game.id)


@socketio.on("move")
def on_move(data):
    with lock:
        user, game = socket_game(data)
        if not game or game.status != "active":
            return
        moves = moves_of(game)
        keep, ply = len(moves), data.get("ply")
        if game.bot_level and isinstance(ply, int) and 0 <= ply < len(moves):
            keep = ply  # برگشت به عقب، فقط در بازی با بات
        board = board_of(moves[:keep])
        color = "w" if game.white_id == user.id else "b"
        move = rules.parse(board, data.get("uci"))
        if rules.turn(board) != color or not move:
            emit("state", game_state(game))
            return
        if keep < len(moves):
            for old in moves[keep:]:
                db.session.delete(old)
            db.session.commit()  # پیش از ثبت حرکت تازه با همان شماره
        apply_move(game, board, move, keep + 1)
    if game.bot_level and game.status == "active":
        socketio.start_background_task(bot_turn, game.id)


@socketio.on("hint")
def on_hint(data):
    """راهنمای نامحدود؛ فقط در بازی با بات (در بازی دونفره تقلب است)."""
    user, game = socket_game(data)
    if not game or not game.bot_level or game.status != "active":
        return
    moves = moves_of(game)
    ply = data.get("ply")
    if not isinstance(ply, int) or not 0 <= ply <= len(moves):
        ply = len(moves)
    board = board_of(moves[:ply])
    if rules.turn(board) != ("w" if game.white_id == user.id else "b"):
        return
    move = bot.hint(board)
    if move:
        emit("hint", {"game_id": game.id, "ply": ply, "uci": move.uci(), "san": board.san(move)})


@socketio.on("chat")
def on_chat(data):
    user, game = socket_game(data)
    if not game or game.bot_level or game.status == "waiting":
        return
    text = str(data.get("text", "")).strip()[:300]
    if text:
        db.session.add(ChatMessage(game_id=game.id, user_id=user.id, text=text))
        db.session.commit()
        socketio.emit("chat", {"user": user.username, "text": text}, to=f"game:{game.id}")


@socketio.on("resign")
def on_resign(data):
    with lock:
        user, game = socket_game(data)
        if not game or game.status != "active":
            return
        finish(game, "0-1" if game.white_id == user.id else "1-0", "تسلیم")
        broadcast(game)


@socketio.on("draw")
def on_draw(data):
    """اولین درخواست پیشنهاد است؛ درخواست طرف مقابل یعنی پذیرش."""
    with lock:
        user, game = socket_game(data)
        if not game or game.status != "active" or game.bot_level:
            return
        if game.draw_offer_by and game.draw_offer_by != user.id:
            finish(game, "1/2-1/2", "توافق دو طرف")
        else:
            game.draw_offer_by = user.id
            db.session.commit()
        broadcast(game)


with app.app_context():
    db.create_all()


if __name__ == "__main__":
    socketio.run(app, host=os.environ.get("HOST", "0.0.0.0"),
                 port=int(os.environ.get("PORT", 5000)), allow_unsafe_werkzeug=True)
