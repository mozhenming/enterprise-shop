"""一次性引导脚本：补齐包 __init__.py 并做导入自检（开发期用，可重复执行）。"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PKGS = [
    ("app", "星辰商城·企业版 应用包"),
    ("app/core", "核心：配置/日志/错误/安全/依赖/链路ID"),
    ("app/api", "HTTP 接口层"),
    ("app/api/v1", "v1 版本路由聚合"),
    ("app/db", "数据库会话与初始化"),
    ("app/schemas", "出入参模型"),
    ("app/models", "ORM 模型"),
    ("app/repositories", "数据访问层"),
    ("app/services", "业务服务层"),
]

for rel, desc in PKGS:
    d = ROOT / rel
    d.mkdir(parents=True, exist_ok=True)
    init = d / "__init__.py"
    if not init.exists():  # 只补缺失的，绝不覆盖已有聚合代码
        init.write_text(f'"""{desc}。"""\n', encoding="utf-8")

from app.main import app  # noqa: E402  （导入即验证整条依赖链）

paths = sorted({getattr(r, "path", "") for r in app.routes if getattr(r, "path", "").startswith("/api")})
print(f"import ok, api routes = {len(paths)}")
for p in paths:
    print(" ", p)
