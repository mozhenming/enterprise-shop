"""路由依赖：解析 Bearer 令牌 → 用户。

这里集中处理「三种身份」的分叉，路由层不再各写一遍：
- 没有 Authorization 头 → 游客（optional 依赖返回 None）；
- 有头但令牌无效/已登出 → 一律 401（绝不降级成游客，否则登出失效测不出来）；
- 有效 → 返回 User。
"""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..db.session import get_db
from ..models import User
from ..services import auth_service


def _raw_token(request: Request) -> str:
    header = request.headers.get("authorization") or ""
    parts = header.split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    # 常见错误：直接把裸 token 放进 Authorization，或漏了 Bearer 前缀
    if len(parts) == 1 and len(parts[0]) > 20:
        return parts[0].strip()
    return ""


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = _raw_token(request)
    if not token:
        return None
    return auth_service.authenticate(db, token)


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = _raw_token(request)
    if not token:
        raise AppError("AUTH_REQUIRED", "未登录，请先登录", status=401,
                       hint="先 POST /api/v1/auth/login 拿 token，再带 Authorization: Bearer <token>")
    return auth_service.authenticate(db, token)


@dataclass
class AuthCtx:
    user: User
    jti: str


def auth_ctx(request: Request, db: Session = Depends(get_db)) -> AuthCtx:
    """登出用：既要用户，也要令牌的 jti（才知道注销哪一个）。"""
    token = _raw_token(request)
    if not token:
        raise AppError("AUTH_REQUIRED", "未登录，请先登录", status=401,
                       hint="先 POST /api/v1/auth/login 拿 token")
    user = auth_service.authenticate(db, token)
    data = auth_service.token_payload(token) or {}
    return AuthCtx(user=user, jti=str(data.get("jti") or ""))
