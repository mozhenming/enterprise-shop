"""订单域：订单主表 + 明细快照 + 状态机常量。

两个企业级习惯：
- 下单时把商品名与单价**快照**进 order_items，商品后来改价改名不影响历史订单；
- 金额只存整数分（amount_cent），字符串金额由 schema 层格式化输出，杜绝浮点误差。
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.session import Base

# 状态机：CREATED -> PAID -> SHIPPED -> COMPLETED；CREATED/PAID -> CANCELLED
STATUS_CREATED = "CREATED"
STATUS_PAID = "PAID"
STATUS_SHIPPED = "SHIPPED"
STATUS_COMPLETED = "COMPLETED"
STATUS_CANCELLED = "CANCELLED"

ALL_STATUS = (STATUS_CREATED, STATUS_PAID, STATUS_SHIPPED, STATUS_COMPLETED, STATUS_CANCELLED)
CANCELLABLE = (STATUS_CREATED, STATUS_PAID)
SHIPPABLE = (STATUS_PAID,)
COMPLETABLE = (STATUS_SHIPPED,)


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_no: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default=STATUS_CREATED, index=True, nullable=False)
    amount_cent: Mapped[int] = mapped_column(Integer, nullable=False)
    address_id: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    address_snapshot: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    remark: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    # 幂等键：同一用户同一把钥匙只产生一个订单
    idempotency_key: Mapped[str] = mapped_column(String(64), default="", index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    paid_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    shipped_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    cancelled_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)

    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    sku_id: Mapped[int] = mapped_column(Integer, nullable=False)
    sku_code: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    price_cent: Mapped[int] = mapped_column(Integer, nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_cent: Mapped[int] = mapped_column(Integer, nullable=False)

    order: Mapped[Order] = relationship(back_populates="items")
