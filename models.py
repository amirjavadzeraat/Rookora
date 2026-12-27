"""مدل‌های پایگاه داده."""
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def now():
    return datetime.now(timezone.utc)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    rating = db.Column(db.Integer, default=1200, nullable=False)
    wins = db.Column(db.Integer, default=0, nullable=False)
    losses = db.Column(db.Integer, default=0, nullable=False)
    draws = db.Column(db.Integer, default=0, nullable=False)


class Game(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(8), unique=True, nullable=False)
    kind = db.Column(db.String(10), nullable=False)  # room / random / bot / challenge
    status = db.Column(db.String(10), default="waiting", nullable=False)  # waiting / active / over
    white_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    black_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    bot_level = db.Column(db.String(10))
    result = db.Column(db.String(10))
    reason = db.Column(db.String(60))
    draw_offer_by = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=now)


class Move(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    game_id = db.Column(db.Integer, db.ForeignKey("game.id"), index=True, nullable=False)
    ply = db.Column(db.Integer, nullable=False)
    uci = db.Column(db.String(5), nullable=False)
    san = db.Column(db.String(12), nullable=False)
    fen = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, default=now)
    __table_args__ = (db.UniqueConstraint("game_id", "ply"),)


class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    game_id = db.Column(db.Integer, db.ForeignKey("game.id"), index=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    text = db.Column(db.String(300), nullable=False)
    created_at = db.Column(db.DateTime, default=now)


class PrivateMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey("user.id"), index=True, nullable=False)
    text = db.Column(db.String(500), nullable=False)
    read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=now)


class Challenge(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey("user.id"), index=True, nullable=False)
    status = db.Column(db.String(10), default="pending", nullable=False)
    created_at = db.Column(db.DateTime, default=now)
