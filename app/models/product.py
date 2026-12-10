"""商品域：分类 / SPU / SKU / 库存流水。

为什么要 SPU + SKU 两层：
- 商品列表要展示"机械键盘 K87 ¥399 起"，这是 SPU；
- 下单扣的是具体规格的库存（黑轴/红轴各 100 件），这是 SKU；
- 库存流水表让"为什么少了一件"可追溯，是真实电商的标配。
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.session import Base


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(32), nullable=False)
    slug: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    title: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    subtitle: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    # 展示价（分）：等于该 SPU 下最低 SKU 价，列表页直接用，避免前端二次聚合
    price_cent: Mapped[int] = mapped_column(Integer, nullable=False)
    cover_color: Mapped[str] = mapped_column(String(16), default="#2946e8", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="ON_SALE", nullable=False)  # ON_SALE / OFF_SHELF
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    skus: Mapped[list["Sku"]] = relationship(back_populates="product", cascade="all, delete-orphan")


class Sku(Base):
    __tablename__ = "skus"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    sku_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(60), nullable=False)
    price_cent: Mapped[int] = mapped_column(Integer, nullable=False)
    stock: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    product: Mapped[Product] = relationship(back_populates="skus")


class StockLog(Base):
    """库存流水：每次扣减/回补都留一条，金额与数量有争议时按它查。"""

    __tablename__ = "stock_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("skus.id"), index=True)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)  # 负数=扣减，正数=回补
    reason: Mapped[str] = mapped_column(String(32), nullable=False)  # ORDER_CREATED / ORDER_CANCELLED
    order_no: Mapped[str] = mapped_column(String(40), default="", index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
