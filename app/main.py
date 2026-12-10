"""应用入口：create_app()。

分层约定：路由只做「参数校验 + 调服务」，业务规则全部在 services/，SQL 全部在 repositories/。
这里只负责三件事：装配中间件、挂路由、托管店面静态页。
"""
from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger

from .api.v1 import api_router
from .core.config import BASE_DIR, settings
from .core.errors import install_error_handlers
from .core.logging import setup_logging
from .core.trace import get_trace_id, new_trace_id
from .db.init_db import init_schema, seed_if_empty

setup_logging()


def create_app() -> FastAPI:
    # 生产缺密钥就地在装配阶段炸掉：绝不带开发密钥起来（fail fast）
    _ = settings.resolved_secret
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=("企业级电商被测系统（CasePilot 靶场）。分层架构：api → services → repositories → models。\n\n"
                     "金额一律整数分；下单支持 Idempotency-Key 幂等；订单状态机 "
                     "CREATED → PAID → SHIPPED → COMPLETED，CREATED/PAID → CANCELLED。"),
        docs_url="/docs",
        redoc_url=None,
    )

    install_error_handlers(app)

    @app.middleware("http")
    async def trace_and_log(request: Request, call_next):
        tid = new_trace_id()
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.bind(trace_id=tid).exception("请求异常 {} {}", request.method, request.url.path)
            raise
        cost = int((time.perf_counter() - t0) * 1000)
        response.headers["X-Trace-Id"] = tid
        # 只记方法/路径/状态/耗时，不记请求体：避免口令进日志
        logger.bind(trace_id=tid).info("{} {} -> {} {}ms", request.method, request.url.path,
                                       response.status_code, cost)
        return response

    @app.on_event("startup")
    def _startup():
        init_schema()
        seed_if_empty()
        logger.info("{} v{} 启动完成，env={} db={}", settings.app_name, settings.version,
                    settings.env, settings.db_path)

    app.include_router(api_router)

    static_dir = BASE_DIR / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(static_dir / "index.html")

    @app.get("/healthz", include_in_schema=False)
    def healthz():
        # 给容器编排用的极简探活（不带信封，k8s/docker healthcheck 直接看 200）
        return {"ok": True}

    return app


app = create_app()
