"""认证相关请求/响应模型（pydantic v2 负责第一道路由层校验）。"""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=32, description="登录用户名，3-32 位")
    password: str = Field(min_length=6, max_length=64, description="密码，6-64 位")
    email: str = Field(min_length=5, max_length=120, description="邮箱")
    nickname: str = Field(default="", max_length=32)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=120, description="用户名或邮箱")
    password: str = Field(min_length=1, max_length=64)


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    nickname: str
    created_at: dt.datetime | None = None


class TokenOut(BaseModel):
    token: str
    token_type: str = "Bearer"
    expires_in: int
    user: UserOut
