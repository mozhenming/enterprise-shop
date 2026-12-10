"""商品路由：分类、列表（搜索/筛选/分页/排序）、详情、SKU 列表。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...core.config import settings
from ...db.session import get_db
from ...schemas.common import Envelope, ok
from ...schemas.shop import CategoryOut, ProductOut, SkuOut
from ...services import catalog_service

router = APIRouter(tags=["商品"])


@router.get("/categories", response_model=Envelope[list[CategoryOut]], summary="分类列表")
def categories(db: Session = Depends(get_db)):
    return ok(catalog_service.categories(db))


@router.get("/products", summary="商品列表：关键词搜索 + 分类筛选 + 分页（size 1-50）+ 排序")
def products(
    q: str = Query(default="", max_length=50, description="关键词，匹配标题/副标题"),
    category_id: int | None = Query(default=None, gt=0, description="分类 id"),
    page: int = Query(default=1, ge=1, description="页码，从 1 开始"),
    size: int = Query(default=10, ge=1, le=settings.page_size_max, description="每页条数 1-50"),
    sort: str = Query(default="default", pattern="^(default|price_asc|price_desc|new)$"),
    db: Session = Depends(get_db),
):
    return ok(catalog_service.products(db, q=q, category_id=category_id, page=page, size=size, sort=sort))


@router.get("/products/{product_id}", response_model=Envelope[ProductOut], summary="商品详情（含全部 SKU 与库存）")
def product_detail(product_id: int, db: Session = Depends(get_db)):
    return ok(catalog_service.product_detail(db, product_id))


@router.get("/products/{product_id}/skus", response_model=Envelope[list[SkuOut]], summary="商品 SKU 列表")
def product_skus(product_id: int, db: Session = Depends(get_db)):
    return ok(catalog_service.skus(db, product_id))
