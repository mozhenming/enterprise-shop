"""日志：loguru 一处配置，控制台 + 按天滚动文件。

约定：
- 每条日志带 trace_id（由中间件塞进 logger.bind）；
- 访问日志只记方法/路径/状态/耗时，不记请求体（避免口令进日志——这是红线）。
"""
from __future__ import annotations

import sys

from loguru import logger

from .config import BASE_DIR, settings

_configured = False


def setup_logging() -> None:
    global _configured
    if _configured:
        return
    logger.remove()
    fmt = ("<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | <level>{level: <7}</level> | "
           "<cyan>{extra[trace_id]}</cyan> | <level>{message}</level>")
    logger.add(sys.stderr, level=settings.log_level, format=fmt, colorize=True,
               filter=lambda r: r["extra"].setdefault("trace_id", "-") or True)
    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)
    logger.add(log_dir / "shop-{time:YYYYMMDD}.log", level=settings.log_level,
               rotation="00:00", retention="14 days", encoding="utf-8",
               format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <7} | {extra[trace_id]} | {message}")
    _configured = True
