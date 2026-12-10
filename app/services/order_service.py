"""订单服务：下单 / 支付 / 取消 / 查询。

下单是本项目最容易出事故的一段，规则写得直白些：
1. 必须有本人的收货地址（地址不属于本人 = 404，不泄露他人地址是否存在）；
2. 购物车为空 → 409（不是 200 空订单）；
3. 逐条 SKU 条件扣库存（`stock >= qty` 才更新），任何一条不足 → 整单放弃，已扣的回滚；
4. 金额 = Σ SKU 单价 × 数量，全程整数分；
5. 同一用户带同一个 Idempotency-Key 重复提交 → 返回**同一张**订单（200），不重复扣库存；
6. 状态机：CREATED/PAID 可取消（取消回补库存），CANCELLED 再取消 → 409。
"""
from __future__ import annotations

import datetime as dt
import random

from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..models import User
from ..models.order import (CANCELLABLE, COMPLETABLE, SHIPPABLE, STATUS_CANCELLED, STATUS_COMPLETED,
                            STATUS_CREATED, STATUS_PAID, STATUS_SHIPPED)
from ..repositories import cart_repo, order_repo, product_repo
from ..schemas.shop import yuan


def _order_no() -> str:
    return "SO" + dt.datetime.now().strftime("%Y%m%d%H%M%S") + f"{random.randint(0, 999):03d}"


def _addr_text(a) -> str:
    return f"{a.province}{a.city}{a.district}{a.detail}（{a.receiver} {a.phone}）"


def _order_out(o) -> dict:
    items = [{"sku_id": it.sku_id, "sku_code": it.sku_code, "title": it.title,
              "price_cent": it.price_cent, "price": yuan(it.price_cent), "qty": it.qty,
              "amount_cent": it.amount_cent, "amount": yuan(it.amount_cent)} for it in o.items]
    return {"order_no": o.order_no, "status": o.status, "amount_cent": o.amount_cent,
            "amount": yuan(o.amount_cent), "address": o.address_snapshot, "remark": o.remark,
            "items": items, "created_at": o.created_at, "paid_at": o.paid_at,
            "shipped_at": o.shipped_at, "completed_at": o.completed_at,
            "cancelled_at": o.cancelled_at}


def create_from_cart(db: Session, user: User, *, address_id: int | None, remark: str = "",
                     idempotency_key: str = "") -> tuple[dict, bool]:
    """返回 (订单, 是否幂等重放)。

    地址规则：显式传 address_id 就用它（必须是自己的，否则 404）；
    不传则用默认地址；两者都没有 → 422「请先添加收货地址」。
    """
    if idempotency_key:
        exist = order_repo.by_idempotency(db, user.id, idempotency_key)
        if exist:
            return _order_out(exist), True

    if address_id:
        addr = cart_repo.address_of(db, user.id, address_id)
        if not addr:
            raise AppError("ADDRESS_NOT_FOUND", f"收货地址 {address_id} 不存在", status=404,
                           hint="先 GET /api/v1/addresses 选一个自己的地址，或 POST 新增")
    else:
        addr = cart_repo.default_address(db, user.id)
        if not addr:
            raise AppError("ADDRESS_REQUIRED", "请先添加收货地址", status=422,
                           hint="POST /api/v1/addresses 新增地址（is_default=true），或下单时显式传 address_id")

    cart = cart_repo.ensure_cart(db, user.id)
    items = cart_repo.items_of(db, cart.id)
    if not items:
        raise AppError("CART_EMPTY", "购物车为空，无法下单", status=409,
                       hint="先 POST /api/v1/cart/items 加购，再下单")

    total_cent = 0
    prepared = []
    for it in items:
        sku = product_repo.sku_by_id(db, it.sku_id)
        if not sku:
            raise AppError("SKU_NOT_FOUND", f"购物车里的 SKU {it.sku_id} 已下架", status=409,
                           hint="从购物车移除该商品后重试")
        total_cent += sku.price_cent * it.qty
        prepared.append((sku, it.qty))

    order_no = _order_no()
    # 先扣库存，再落订单：任何一条扣不动就整单回滚（显式 rollback，避免半扣状态被后续提交带走）
    for sku, qty in prepared:
        if not order_repo.try_deduct_stock(db, sku.id, qty):
            db.rollback()
            raise AppError("STOCK_NOT_ENOUGH", f"库存不足：{sku.title} 仅剩 {order_repo.stock_of(db, sku.id)} 件",
                           status=409, hint="减少数量或移除该商品后重新下单")
        order_repo.log_stock(db, sku_id=sku.id, delta=-qty, reason="ORDER_CREATED", order_no=order_no)

    order = order_repo.create_order(
        db, order_no=order_no, user_id=user.id, status=STATUS_CREATED, amount_cent=total_cent,
        address_id=addr.id, address_snapshot=_addr_text(addr), remark=remark,
        idempotency_key=idempotency_key or "")
    for sku, qty in prepared:
        order_repo.add_item(db, order_id=order.id, sku_id=sku.id, sku_code=sku.sku_code,
                            title=sku.title, price_cent=sku.price_cent, qty=qty,
                            amount_cent=sku.price_cent * qty)

    for it in items:  # 下单成功才清空购物车
        db.delete(it)
    db.commit()
    db.refresh(order)
    return _order_out(order), False


def pay(db: Session, user: User, order_no: str) -> dict:
    o = order_repo.by_no(db, order_no)
    if not o or o.user_id != user.id:
        raise AppError("ORDER_NOT_FOUND", f"订单 {order_no} 不存在", status=404,
                       hint="GET /api/v1/orders 查看自己的订单列表")
    if o.status == STATUS_PAID:
        return _order_out(o)  # 重复支付幂等：返回当前状态，不报错
    if o.status != STATUS_CREATED:
        raise AppError("ORDER_STATE_INVALID", f"订单当前状态 {o.status} 不能支付", status=409,
                       hint="只有 CREATED 状态可支付；已取消订单请重新下单")
    o.status = STATUS_PAID
    o.paid_at = dt.datetime.now()
    db.commit()
    db.refresh(o)
    return _order_out(o)


def cancel(db: Session, user: User, order_no: str, reason: str = "") -> dict:
    o = order_repo.by_no(db, order_no)
    if not o or o.user_id != user.id:
        raise AppError("ORDER_NOT_FOUND", f"订单 {order_no} 不存在", status=404,
                       hint="GET /api/v1/orders 查看自己的订单列表")
    if o.status == STATUS_CANCELLED:
        raise AppError("ORDER_STATE_INVALID", "订单已取消，不能重复取消", status=409,
                       hint="无需再次取消；如需购买请重新下单")
    if o.status not in CANCELLABLE:
        raise AppError("ORDER_STATE_INVALID", f"订单当前状态 {o.status} 不能取消", status=409,
                       hint="已发货/已完成的订单不能取消")

    for it in o.items:  # 取消回补库存，并留流水
        order_repo.restore_stock(db, it.sku_id, it.qty)
        order_repo.log_stock(db, sku_id=it.sku_id, delta=it.qty, reason="ORDER_CANCELLED",
                             order_no=o.order_no)
    o.status = STATUS_CANCELLED
    o.cancelled_at = dt.datetime.now()
    if reason:
        o.remark = (o.remark + " | 取消原因：" + reason)[:200]
    db.commit()
    db.refresh(o)
    return _order_out(o)


def _own_order(db: Session, user: User, order_no: str):
    o = order_repo.by_no(db, order_no)
    if not o or o.user_id != user.id:
        raise AppError("ORDER_NOT_FOUND", f"订单 {order_no} 不存在", status=404,
                       hint="GET /api/v1/orders 查看自己的订单列表")
    return o


def ship(db: Session, user: User, order_no: str) -> dict:
    """发货：PAID → SHIPPED。其余状态一律 409（状态机白名单）。"""
    o = _own_order(db, user, order_no)
    if o.status not in SHIPPABLE:
        raise AppError("ORDER_STATE_INVALID", f"订单当前状态 {o.status} 不能发货", status=409,
                       hint="只有 PAID（已支付）订单可发货；CREATED 请先支付")
    o.status = STATUS_SHIPPED
    o.shipped_at = dt.datetime.now()
    db.commit()
    db.refresh(o)
    return _order_out(o)


def complete(db: Session, user: User, order_no: str) -> dict:
    """确认收货：SHIPPED → COMPLETED。未发货就确认收货 → 409。"""
    o = _own_order(db, user, order_no)
    if o.status not in COMPLETABLE:
        raise AppError("ORDER_STATE_INVALID", f"订单当前状态 {o.status} 不能确认收货", status=409,
                       hint="只有 SHIPPED（已发货）订单可确认收货")
    o.status = STATUS_COMPLETED
    o.completed_at = dt.datetime.now()
    db.commit()
    db.refresh(o)
    return _order_out(o)


def list_orders(db: Session, user: User, *, status: str = "", page: int = 1, size: int = 10) -> dict:
    if status and status not in (STATUS_CREATED, STATUS_PAID, STATUS_SHIPPED,
                                 STATUS_COMPLETED, STATUS_CANCELLED):
        raise AppError("PARAM_INVALID", f"未知订单状态 {status}", status=422,
                       hint="可用状态：CREATED/PAID/SHIPPED/COMPLETED/CANCELLED")
    rows, total = order_repo.list_orders(db, user_id=user.id, status=status, page=page, size=size)
    return {"items": [_order_out(o) for o in rows], "total": total, "page": page, "size": size}


def detail(db: Session, user: User, order_no: str) -> dict:
    o = order_repo.by_no(db, order_no)
    if not o or o.user_id != user.id:
        raise AppError("ORDER_NOT_FOUND", f"订单 {order_no} 不存在", status=404,
                       hint="GET /api/v1/orders 查看自己的订单列表")
    return _order_out(o)
