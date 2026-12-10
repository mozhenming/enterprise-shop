"""统一错误模型 + 异常处理器。

对外只有一种错误形状，前端和测试脚本都不需要猜：
    {"code": "ORDER_STOCK_NOT_ENOUGH", "message": "...", "hint": "...", "trace_id": "..."}
设计要点：
- code 给机器（稳定、可断言），message 给人，hint 给"下一步做什么"；
- trace_id 与访问日志里的同一个，用户报障时能直接定位到那一条日志；
- 5xx 不把堆栈吐给调用方（只进日志），4xx 保留可读原因。
"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from loguru import logger
from starlette.exceptions import HTTPException as StarletteHTTPException

from .trace import get_trace_id


class AppError(Exception):
    """业务异常：主动抛，带稳定 code 与可选 hint。"""

    def __init__(self, code: str, message: str, status: int = 400, hint: str = "", detail=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.hint = hint
        self.detail = detail


def error_body(code: str, message: str, hint: str = "", detail=None) -> dict:
    body = {"code": code, "message": message, "hint": hint, "trace_id": get_trace_id()}
    if detail is not None:
        body["detail"] = detail
    return body


# 常见 HTTP 状态给一句人话建议，避免前端只看到 400 干瞪眼
HTTP_HINT = {
    400: "检查请求参数名与必填项",
    401: "确认已登录且 Authorization 是 Bearer <token>，token 未过期",
    403: "当前账号无权访问该资源",
    404: "检查路径与资源 id 是否存在",
    409: "当前状态不允许该操作，先查询最新状态",
    422: "参数格式或取值不在允许范围，对照接口文档",
    429: "请求过于频繁，稍后重试",
}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        logger.bind(trace_id=get_trace_id()).warning(
            "业务异常 {} {} -> {} {}", request.method, request.url.path, exc.code, exc.message)
        return JSONResponse(status_code=exc.status,
                            content=error_body(exc.code, exc.message, exc.hint, exc.detail))

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        # 把 pydantic 的报错压成一句人话，同时保留原始字段路径
        fields = []
        for e in exc.errors():
            loc = ".".join(str(x) for x in e.get("loc", []) if x != "body")
            fields.append(f"{loc or 'body'}: {e.get('msg')}")
        msg = "；".join(fields[:3]) or "请求参数不合法"
        return JSONResponse(status_code=422,
                            content=error_body("PARAM_INVALID", msg, HTTP_HINT[422],
                                               [f for f in fields]))

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        detail = exc.detail if isinstance(exc.detail, str) else "请求失败"
        code = f"HTTP_{exc.status_code}"
        return JSONResponse(status_code=exc.status_code,
                            content=error_body(code, detail, HTTP_HINT.get(exc.status_code, "")))

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        tid = get_trace_id()
        logger.bind(trace_id=tid).exception("未捕获异常 {} {}", request.method, request.url.path)
        return JSONResponse(status_code=500,
                            content=error_body("INTERNAL_ERROR", "服务内部错误，请把 trace_id 提供给维护者",
                                               "", tid))
