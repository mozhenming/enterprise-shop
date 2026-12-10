"""购物车服务。

三条业务约定（接口文档里同步写明，测试可直接照此断言）：
1. 没有 Authorization 头 = 游客 → 200 + 空购物车（这是"未登录也能看"的优雅退化）；
2. 带了无效/已登出的 token = 401（绝不能当游客放过，否则"登出失效"永远测不出来）；
3. 同一 SKU 重复加购是累加数量，单条上限 99；超过库存直接 409。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..models import User
from ..repositories import cart_repo, product_repo
from ..schemas.shop import yuan

MAX_QTY_PER_ITEM = 99


def _item_out(item, sku) -> dict:
    amount = sku.price_cent * item.qty
    return {"id": item.id, "sku_id": sku.id, "sku_code": sku.sku_code, "title": sku.title,
            "qty": item.qty, "price_cent": sku.price_cent, "price": yuan(sku.price_cent),
            "amount_cent": amount, "amount": yuan(amount), "stock": sku.stock}


def view(db: Session, user: User) -> dict:
    cart = cart_repo.ensure_cart(db, user.id)
    db.commit()
    items, total_qty, total_cent = [], 0, 0
    for it in cart_repo.items_of(db, cart.id):
        sku = product_repo.sku_by_id(db, it.sku_id)
        if not sku:  # SKU 被下架的兜底：直接跳过，不让历史数据把购物车搞崩
            continue
        out = _item_out(it, sku)
        items.append(out)
        total_qty += out["qty"]
        total_cent += out["amount_cent"]
    return {"items": items, "total_qty": total_qty, "amount_cent": total_cent, "amount": yuan(total_cent)}


def guest_view() -> dict:
    """游客：结构一致的空车，前端不用写两套渲染分支。"""
    return {"items": [], "total_qty": 0, "amount_cent": 0, "amount": "0.00"}


def add(db: Session, user: User, *, sku_id: int, qty: int) -> dict:
    sku = product_repo.sku_by_id(db, sku_id)
    if not sku:
        raise AppError("SKU_NOT_FOUND", f"SKU {sku_id} 不存在", status=404,
                       hint="先 GET /api/v1/products/{id} 拿到 skus 列表再下单")
    cart = cart_repo.ensure_cart(db, user.id)
    exist = cart_repo.item_by_sku(db, cart.id, sku_id)
    target_qty = (exist.qty if exist else 0) + qty
    if target_qty > MAX_QTY_PER_ITEM:
        raise AppError("CART_QTY_LIMIT", f"单个商品最多 {MAX_QTY_PER_ITEM} 件", status=409,
                       hint="改小数量，或分成多笔订单")
    if target_qty > sku.stock:
        raise AppError("STOCK_NOT_ENOUGH", f"库存不足：当前可售 {sku.stock} 件", status=409,
                       hint="减少数量，或换一个有库存的规格")
    if exist:
        exist.qty = target_qty
        db.flush()
    else:
        cart_repo.add_item(db, cart.id, sku_id, qty)
    db.commit()
    return view(db, user)


def update_qty(db: Session, user: User, *, item_id: int, qty: int) -> dict:
    cart = cart_repo.ensure_cart(db, user.id)
    item = cart_repo.item_by_id(db, cart.id, item_id)
    if not item:
        raise AppError("CART_ITEM_NOT_FOUND", f"购物车条目 {item_id} 不存在", status=404,
                       hint="先 GET /api/v1/cart 拿当前条目 id")
    sku = product_repo.sku_by_id(db, item.sku_id)
    if qty > (sku.stock if sku else 0):
        raise AppError("STOCK_NOT_ENOUGH", f"库存不足：当前可售 {sku.stock if sku else 0} 件",
                       status=409, hint="减少数量后重试")
    item.qty = qty
    db.commit()
    return view(db, user)


def remove(db: Session, user: User, *, item_id: int) -> dict:
    cart = cart_repo.ensure_cart(db, user.id)
    item = cart_repo.item_by_id(db, cart.id, item_id)
    if not item:
        raise AppError("CART_ITEM_NOT_FOUND", f"购物车条目 {item_id} 不存在", status=404,
                       hint="条目可能已被删除，刷新购物车")
    db.delete(item)
    db.commit()
    return view(db, user)
