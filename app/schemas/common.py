"""统一响应信封。

所有成功响应长这样（前端与测试脚本只需要认一种结构）：
    {"code": 0, "message": "ok", "data": {...}, "trace_id": "..."}
"""
from __future__ import annotations

from typing import Generic, TypeVar

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..core.trace import get_trace_id

T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):
    code: int = 0
    message: str = "ok"
    data: T | None = None
    trace_id: str = ""


def ok(data=None, message: str = "ok") -> dict:
    return {"code": 0, "message": message, "data": data, "trace_id": get_trace_id()}


def ok_response(data=None, message: str = "ok", status: int = 200) -> JSONResponse:
    """需要自定义状态码时用它：统一走 jsonable_encoder，datetime/Decimal 不会炸序列化。"""
    return JSONResponse(status_code=status, content=jsonable_encoder(ok(data, message)))


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int
