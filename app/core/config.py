"""应用配置：一处收口，全部来自环境变量 / .env。

企业项目里配置散落在代码各处是事故来源之一，这里统一用 pydantic-settings 管理：
- 变量名统一 `SHOP_` 前缀，避免和宿主环境冲突；
- 生产环境（SHOP_ENV=prod）不提供默认密钥，缺失直接拒绝启动；
- 数据库地址支持覆盖，默认落项目内 data/shop.db，方便离线演示。
"""
from __future__ import annotations

import pathlib

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent.parent  # app/core/config.py -> 项目根

# 开发用占位密钥：只允许 dev 环境使用，prod 必须显式配置
DEV_SECRET = "dev-only-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SHOP_", env_file=str(BASE_DIR / ".env"),
                                      env_file_encoding="utf-8", extra="ignore")

    env: str = "dev"
    app_name: str = "星辰商城·企业版"
    version: str = "0.1.0"

    database_url: str = "sqlite:///./data/shop.db"
    secret_key: str = ""
    token_ttl_min: int = 120

    log_level: str = "INFO"
    host: str = "127.0.0.1"
    port: int = 8700

    # 分页硬上限：接口文档里承诺 size 1-50，代码这里是唯一真源
    page_size_max: int = 50

    @property
    def resolved_secret(self) -> str:
        if self.secret_key:
            return self.secret_key
        if self.env == "prod":
            raise RuntimeError("生产环境必须设置 SHOP_SECRET_KEY，拒绝使用开发密钥启动")
        return DEV_SECRET

    @property
    def db_path(self) -> pathlib.Path:
        """SQLite 的相对路径统一按项目根目录解析，避免受启动时工作目录影响。"""
        if not self.database_url.startswith("sqlite:///"):
            raise ValueError("本演示项目只支持 SQLite；换 MySQL 请改 db/session.py 并补驱动")
        raw = self.database_url.replace("sqlite:///", "", 1)
        p = pathlib.Path(raw)
        return p if p.is_absolute() else (BASE_DIR / p)


settings = Settings()
