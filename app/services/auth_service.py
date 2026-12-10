"""认证服务：注册 / 登录 / 登出 / 令牌换用户。

三条容易踩的坑，这里都按"真实系统"处理：
1. 用户名或邮箱重复 → 409（而不是 500 让数据库唯一约束炸出来）；
2. 密码错误 → 401 且文案固定为「用户名或密码错误」（不区分是账号不存在还是密码错，防枚举）；
3. 登出 → 把 jti 标记 revoked，旧 token 立即 401（不是等它自然过期）。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..core import security
from ..core.config import settings
from ..core.errors import AppError
from ..models import User
from ..repositories import user_repo


def _user_out(u: User) -> dict:
    return {"id": u.id, "username": u.username, "email": u.email,
            "nickname": u.nickname, "created_at": u.created_at}


def register(db: Session, *, username: str, password: str, email: str, nickname: str = "") -> dict:
    if user_repo.by_username(db, username):
        raise AppError("USERNAME_TAKEN", "用户名已被注册", status=409,
                       hint="换一个用户名，或直接用已有账号登录")
    # 邮箱唯一：这里用简单判断，真实项目一般还要走邮箱验证
    from sqlalchemy import select
    if db.scalar(select(User).where(User.email == email)):
        raise AppError("EMAIL_TAKEN", "邮箱已被注册", status=409,
                       hint="换一个邮箱，或直接用已有账号登录")

    u = user_repo.create(db, username=username, email=email,
                         password_hash=security.hash_password(password), nickname=nickname)
    db.commit()
    db.refresh(u)  # created_at 是数据库默认值，刷一次才能返回给调用方
    return _user_out(u)


def login(db: Session, *, account: str, password: str) -> dict:
    u = user_repo.by_username_or_email(db, account)
    # 账号不存在与密码错误返回同一文案：不给撞库留探测口
    if not u or not security.verify_password(password, u.password_hash):
        raise AppError("AUTH_INVALID_CREDENTIALS", "用户名或密码错误", status=401,
                       hint="核对测试数据里的 username/password；新库需要先注册")
    if u.status != "ACTIVE":
        raise AppError("USER_DISABLED", "账号已被停用", status=403, hint="联系管理员恢复账号")

    token, jti, exp = security.issue_token(u.id)
    user_repo.save_token(db, jti=jti, user_id=u.id, expires_at=exp)
    db.commit()
    return {"token": token, "token_type": "Bearer", "expires_in": settings.token_ttl_min * 60,
            "user": _user_out(u)}


def logout(db: Session, *, jti: str) -> dict:
    changed = user_repo.revoke_token(db, jti)
    db.commit()
    return {"revoked": bool(changed)}


def authenticate(db: Session, token: str) -> User:
    """令牌 -> 用户。所有失败分支统一 401，但文案区分"没登录"和"登录已失效"。"""
    data = security.decode_token(token)
    if not data:
        raise AppError("AUTH_TOKEN_INVALID", "登录已失效，请重新登录", status=401,
                       hint="token 无效或已过期，重新调用 /api/v1/auth/login 获取")
    if not user_repo.token_active(db, data["jti"]):
        raise AppError("AUTH_TOKEN_INVALID", "登录已失效，请重新登录", status=401,
                       hint="该 token 已登出或被注销，重新登录")
    u = user_repo.by_id(db, int(data["sub"]))
    if not u:
        raise AppError("AUTH_TOKEN_INVALID", "登录已失效，请重新登录", status=401, hint="账号不存在")
    if u.status != "ACTIVE":
        raise AppError("USER_DISABLED", "账号已被停用", status=403, hint="联系管理员")
    return u


def token_payload(token: str) -> dict | None:
    return security.decode_token(token)
