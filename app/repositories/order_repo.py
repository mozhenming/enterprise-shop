"""订单仓储 + 库存扣减（在仓储层做行级原子更新）。"""
from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..models import Order, OrderItem, Sku, StockLog


def by_no(db: Session, order_no: str) -> Order | None:
    return db.scalar(select(Order).where(Order.order_no == order_no))


def by_idempotency(db: Session, user_id: int, key: str) -> Order | None:
    if not key:
        return None
    return db.scalar(select(Order).where(Order.user_id == user_id, Order.idempotency_key == key))


def list_orders(db: Session, *, user_id: int, status: str = "", page: int = 1, size: int = 10):
    stmt = select(Order).where(Order.user_id == user_id)
    if status:
        stmt = stmt.where(Order.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(db.scalars(stmt.order_by(Order.id.desc()).offset((page - 1) * size).limit(size)))
    return rows, total


def create_order(db: Session, **kw) -> Order:
    o = Order(**kw)
    db.add(o)
    db.flush()
    return o


def add_item(db: Session, **kw) -> OrderItem:
    it = OrderItem(**kw)
    db.add(it)
    db.flush()
    return it


def try_deduct_stock(db: Session, sku_id: int, qty: int) -> bool:
    """条件更新扣库存：`stock >= qty` 才更新，天然防超卖（并发下由 SQLite 事务串行化保证）。

    返回 False 表示库存不足，调用方必须放弃整笔订单（同一事务里已扣的要回滚）。
    """
    res = db.execute(update(Sku).where(Sku.id == sku_id, Sku.stock >= qty)
                     .values(stock=Sku.stock - qty))
    return res.rowcount == 1


def restore_stock(db: Session, sku_id: int, qty: int) -> None:
    db.execute(update(Sku).where(Sku.id == sku_id).values(stock=Sku.stock + qty))


def log_stock(db: Session, *, sku_id: int, delta: int, reason: str, order_no: str) -> None:
    db.add(StockLog(sku_id=sku_id, delta=delta, reason=reason, order_no=order_no))


def stock_of(db: Session, sku_id: int) -> int:
    return int(db.scalar(select(Sku.stock).where(Sku.id == sku_id)) or 0)
