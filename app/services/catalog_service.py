"""商品服务：把 ORM 对象转成对外结构（含"起价"和总库存）。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..repositories import product_repo
from ..schemas.shop import yuan


def _sku_out(s) -> dict:
    return {"id": s.id, "sku_code": s.sku_code, "title": s.title,
            "price_cent": s.price_cent, "price": yuan(s.price_cent), "stock": s.stock}


def _product_out(db: Session, p, with_skus: bool = False) -> dict:
    out = {"id": p.id, "category_id": p.category_id, "title": p.title, "subtitle": p.subtitle,
           "price_cent": p.price_cent, "price": yuan(p.price_cent), "cover_color": p.cover_color,
           "status": p.status, "total_stock": product_repo.total_stock(db, p.id)}
    if with_skus:
        out["skus"] = [_sku_out(s) for s in product_repo.skus_of(db, p.id)]
    return out


def categories(db: Session) -> list[dict]:
    return [{"id": c.id, "name": c.name, "slug": c.slug} for c in product_repo.categories(db)]


def products(db: Session, *, q: str = "", category_id: int | None = None,
             page: int = 1, size: int = 10, sort: str = "default") -> dict:
    if category_id and not product_repo.category_by_id(db, category_id):
        raise AppError("CATEGORY_NOT_FOUND", f"分类 {category_id} 不存在", status=404,
                       hint="先调 GET /api/v1/categories 看可选分类")
    rows, total = product_repo.search_products(db, q=q, category_id=category_id,
                                               page=page, size=size, sort=sort)
    return {"items": [_product_out(db, p) for p in rows], "total": total, "page": page, "size": size}


def product_detail(db: Session, pid: int) -> dict:
    p = product_repo.by_id(db, pid)
    if not p:
        raise AppError("PRODUCT_NOT_FOUND", f"商品 {pid} 不存在", status=404,
                       hint="检查商品 id，或先用 GET /api/v1/products 搜索")
    return _product_out(db, p, with_skus=True)


def skus(db: Session, pid: int) -> list[dict]:
    if not product_repo.by_id(db, pid):
        raise AppError("PRODUCT_NOT_FOUND", f"商品 {pid} 不存在", status=404)
    return [_sku_out(s) for s in product_repo.skus_of(db, pid)]
