"""健康检查与元信息：给部署/监控/测试脚本一个便宜的探活入口。"""
from __future__ import annotations

import time

from fastapi import APIRouter
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from fastapi import Depends

from ...core.config import settings
from ...db.session import get_db
from ...models import Order, Product, User
from ...schemas.common import ok

router = APIRouter(tags=["健康检查"])
STARTED_AT = time.time()


@router.get("/health", summary="探活：服务是否可用")
def health():
    return ok({"status": "up", "app": settings.app_name, "version": settings.version,
               "env": settings.env, "uptime_sec": int(time.time() - STARTED_AT)})


@router.get("/meta", summary="元信息：版本 / 环境 / 数据规模")
def meta(db: Session = Depends(get_db)):
    counts = {
        "users": db.scalar(select(func.count()).select_from(User)) or 0,
        "products": db.scalar(select(func.count()).select_from(Product)) or 0,
        "orders": db.scalar(select(func.count()).select_from(Order)) or 0,
    }
    return ok({"app": settings.app_name, "version": settings.version, "env": settings.env,
               "database": "sqlite", "counts": counts,
               "page_size_max": settings.page_size_max,
               "uptime_sec": int(time.time() - STARTED_AT)})
