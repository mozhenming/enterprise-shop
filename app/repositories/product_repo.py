"""商品仓储：列表筛选、搜索、SKU 读取。

搜索用 `LIKE`（SQLite 无全文索引），但对输入做了转义，避免 % 和 _ 被当通配符——
这是「搜索框输入 % 返回全表」这类缺陷的根因，提前堵上。
"""
from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import Category, Product, Sku


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def categories(db: Session) -> list[Category]:
    return list(db.scalars(select(Category).order_by(Category.sort, Category.id)))


def category_by_id(db: Session, cid: int) -> Category | None:
    return db.get(Category, cid)


def search_products(db: Session, *, q: str = "", category_id: int | None = None,
                    page: int = 1, size: int = 10, sort: str = "default") -> tuple[list[Product], int]:
    stmt = select(Product).where(Product.status == "ON_SALE")
    if q:
        kw = f"%{_escape_like(q)}%"
        stmt = stmt.where(or_(Product.title.like(kw, escape="\\"),
                              Product.subtitle.like(kw, escape="\\")))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    order = {
        "price_asc": Product.price_cent.asc(),
        "price_desc": Product.price_cent.desc(),
        "new": Product.id.desc(),
    }.get(sort, Product.id.asc())
    rows = list(db.scalars(stmt.order_by(order).offset((page - 1) * size).limit(size)))
    return rows, total


def by_id(db: Session, pid: int) -> Product | None:
    return db.get(Product, pid)


def skus_of(db: Session, product_id: int) -> list[Sku]:
    return list(db.scalars(select(Sku).where(Sku.product_id == product_id).order_by(Sku.id)))


def sku_by_id(db: Session, sku_id: int) -> Sku | None:
    return db.get(Sku, sku_id)


def total_stock(db: Session, product_id: int) -> int:
    return int(db.scalar(select(func.coalesce(func.sum(Sku.stock), 0)).where(Sku.product_id == product_id)) or 0)
