"""认证路由：注册 / 登录 / 登出 / 我的信息。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.deps import auth_ctx, current_user, AuthCtx
from ...db.session import get_db
from ...models import User
from ...schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut
from ...schemas.common import Envelope, ok, ok_response
from ...services import auth_service

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/register", response_model=Envelope[UserOut], status_code=201, summary="注册（零外部依赖，不需要短信/邮箱验证）")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    data = auth_service.register(db, username=body.username, password=body.password,
                                 email=body.email, nickname=body.nickname)
    return ok_response(data, "注册成功", status=201)


@router.post("/login", response_model=Envelope[TokenOut], summary="登录：用户名或邮箱 + 密码，返回 Bearer token")
def login(body: LoginIn, db: Session = Depends(get_db)):
    return ok(auth_service.login(db, account=body.username, password=body.password))


@router.post("/logout", summary="登出：立即注销当前 token（旧 token 再访问即 401）")
def logout(ctx: AuthCtx = Depends(auth_ctx), db: Session = Depends(get_db)):
    return ok(auth_service.logout(db, jti=ctx.jti), "已登出")


@router.get("/me", response_model=Envelope[UserOut], summary="当前登录用户信息")
def me(user: User = Depends(current_user)):
    return ok({"id": user.id, "username": user.username, "email": user.email,
               "nickname": user.nickname, "created_at": user.created_at})
