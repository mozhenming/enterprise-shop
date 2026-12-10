"""请求链路 ID：一个请求一个 trace_id，贯穿日志与响应体。

用 contextvars 而不是全局变量：FastAPI 的同步路由跑在线程池里，
contextvar 能保证并发请求之间不串号。
"""
from __future__ import annotations

import uuid
from contextvars import ContextVar

_trace_id: ContextVar[str] = ContextVar("trace_id", default="")


def new_trace_id() -> str:
    tid = uuid.uuid4().hex[:12]
    _trace_id.set(tid)
    return tid


def get_trace_id() -> str:
    return _trace_id.get() or "-"
