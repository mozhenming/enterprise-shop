"""用户仓储：只做数据访问，不写业务判断。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AuthToken, User


def by_id(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def by_username_or_email(db: Session, account: str) -> User | None:
    return db.scalar(select(User).where((User.username == account) | (User.email == account)))


def create(db: Session, *, username: str, email: str, password_hash: str, nickname: str = "") -> User:
    u = User(username=username, email=email, password_hash=password_hash, nickname=nickname or username)
    db.add(u)
    db.flush()
    return u


def save_token(db: Session, *, jti: str, user_id: int, expires_at: int) -> AuthToken:
    t = AuthToken(jti=jti, user_id=user_id, expires_at=expires_at, revoked=0)
    db.add(t)
    db.flush()
    return t


def token_active(db: Session, jti: str) -> bool:
    row = db.scalar(select(AuthToken).where(AuthToken.jti == jti, AuthToken.revoked == 0))
    return row is not None


def revoke_token(db: Session, jti: str) -> int:
    row = db.scalar(select(AuthToken).where(AuthToken.jti == jti))
    if not row or row.revoked:
        return 0
    row.revoked = 1
    db.flush()
    return 1
