"""建表与种子数据。

本演示项目用「启动时建表 + 幂等 seed」的轻量方案（单库 SQLite，无需迁移工具）；
schema 变更由 `_ensure_columns()` 做显式补列守卫。接 MySQL/多环境时再引入 alembic。
种子数据是**幂等**的：已有用户就整体跳过，不会重复插入。
"""
from __future__ import annotations

from loguru import logger
from sqlalchemy import func, select

from ..core.security import hash_password
from ..models import Address, Category, Product, Sku, User
from .session import Base, SessionLocal, engine

# 价格表（分）——与 docs/接口文档.md、scripts/selftest.py 三处必须逐位一致
SEED_CATALOG = [
    {"slug": "digital", "name": "数码", "products": [
        {"title": "机械键盘 K87", "subtitle": "87 键｜黑轴 / 红轴可选", "price_cent": 39900,
         "cover_color": "#2946e8",
         "skus": [("K87-BLK", "K87 黑轴", 39900, 100), ("K87-RED", "K87 红轴", 39900, 100)]},
        {"title": "4K 显示器", "subtitle": "27 / 32 英寸 4K IPS", "price_cent": 189900,
         "cover_color": "#0e7490",
         "skus": [("MON-27", "27 英寸 4K", 189900, 0), ("MON-32", "32 英寸 4K", 259900, 0)]},
        {"title": "无线鼠标 M3", "subtitle": "2.4G / 蓝牙双模", "price_cent": 9900,
         "cover_color": "#f59e0b",
         "skus": [("MOU-M3", "M3 标准版", 9900, 200)]},
    ]},
    {"slug": "home", "name": "家居", "products": [
        {"title": "人体工学椅", "subtitle": "网布透气｜腰托可调", "price_cent": 129900,
         "cover_color": "#22a06b",
         "skus": [("CHR-STD", "标准款", 129900, 5), ("CHR-FT", "带脚踏款", 149900, 3)]},
        {"title": "桌面台灯", "subtitle": "国 AA 级｜无频闪", "price_cent": 12900,
         "cover_color": "#e11d48",
         "skus": [("LMP-AA", "暖光版", 12900, 45)]},
        {"title": "保温杯 500ml", "subtitle": "316 不锈钢｜6 小时保温", "price_cent": 6900,
         "cover_color": "#14b8a6",
         "skus": [("CUP-WH", "白色 500ml", 6900, 60), ("CUP-BK", "黑色 500ml", 6900, 60)]},
    ]},
    {"slug": "life", "name": "箱包食品", "products": [
        {"title": "帆布双肩包", "subtitle": "15.6 英寸电脑仓", "price_cent": 15900,
         "cover_color": "#0ea5e9",
         "skus": [("BAG-01", "单色款", 15900, 3)]},
        {"title": "拿铁咖啡券 10 张", "subtitle": "电子券｜有效期 12 个月", "price_cent": 8800,
         "cover_color": "#b45309",
         "skus": [("CPN-LATTE", "10 张装", 8800, 50)]},
    ]},
]

SEED_USERS = [
    ("demo", "demo123", "demo@example.com", "演示账号"),
    ("tester", "test123", "tester@example.com", "测试员"),
]


def init_schema() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_columns()


# 轻量 schema 守卫：SQLite 下 create_all 不会给老库补列，这里显式补齐。
# 正式环境仍推荐 alembic；本文件只保证「老演示库升级后不炸」。
_ADDED_COLUMNS = (
    ("orders", "shipped_at", "DATETIME"),
    ("orders", "completed_at", "DATETIME"),
)


def _ensure_columns() -> None:
    with engine.begin() as conn:
        for table, column, ddl_type in _ADDED_COLUMNS:
            cols = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}
            if cols and column not in cols:
                conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}")
                logger.info("schema 守卫：{}.{} 已补齐", table, column)


def seed_if_empty() -> None:
    db = SessionLocal()
    try:
        if (db.scalar(select(func.count()).select_from(User)) or 0) > 0:
            return
        logger.info("检测到空库，开始灌入演示数据（价格表见 docs/接口文档.md）")

        cat_ids: dict[str, int] = {}
        for sort, c in enumerate(SEED_CATALOG):
            cat = Category(slug=c["slug"], name=c["name"], sort=sort)
            db.add(cat)
            db.flush()
            cat_ids[c["slug"]] = cat.id
            for p in c["products"]:
                prod = Product(category_id=cat.id, title=p["title"], subtitle=p["subtitle"],
                               price_cent=p["price_cent"], cover_color=p["cover_color"], status="ON_SALE")
                db.add(prod)
                db.flush()
                for code, title, price, stock in p["skus"]:
                    db.add(Sku(product_id=prod.id, sku_code=code, title=title,
                               price_cent=price, stock=stock))

        demo = None
        for username, pwd, email, nickname in SEED_USERS:
            u = User(username=username, email=email, password_hash=hash_password(pwd),
                     nickname=nickname, status="ACTIVE")
            db.add(u)
            db.flush()
            if username == "demo":
                demo = u
        if demo:
            db.add(Address(user_id=demo.id, receiver="演示用户", phone="13800000000",
                           province="广东省", city="深圳市", district="南山区",
                           detail="科技园 1 号 A 座 101", is_default=1))
        db.commit()
        logger.info("演示数据就绪：用户 2 个、分类 3 个、SPU 8 个、SKU 12 个")
    except Exception:
        db.rollback()
        logger.exception("灌种子数据失败")
        raise
    finally:
        db.close()
