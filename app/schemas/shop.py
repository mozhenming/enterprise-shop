"""商品/购物车/订单/地址的出入参模型。

金额约定：对外同时给 `price_cent`（整数分，供断言精确比对）和 `price`（形如 "399.00" 的字符串，
供人看）。不用 float——浮点金额是电商事故的经典来源。
"""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field


def yuan(cent: int) -> str:
    """分 -> 元字符串，严格两位小数，不做四舍五入以外的任何"聪明"处理。"""
    sign = "-" if cent < 0 else ""
    cent = abs(int(cent))
    return f"{sign}{cent // 100}.{cent % 100:02d}"


class CategoryOut(BaseModel):
    id: int
    name: str
    slug: str


class SkuOut(BaseModel):
    id: int
    sku_code: str
    title: str
    price_cent: int
    price: str
    stock: int


class ProductOut(BaseModel):
    id: int
    category_id: int
    title: str
    subtitle: str
    price_cent: int
    price: str
    cover_color: str
    status: str
    total_stock: int
    skus: list[SkuOut] = []


class ProductBrief(BaseModel):
    id: int
    category_id: int
    title: str
    subtitle: str
    price_cent: int
    price: str
    cover_color: str
    total_stock: int


class CartItemOut(BaseModel):
    id: int
    sku_id: int
    sku_code: str
    title: str
    qty: int
    price_cent: int
    price: str
    amount_cent: int
    amount: str
    stock: int


class CartOut(BaseModel):
    items: list[CartItemOut] = []
    total_qty: int = 0
    amount_cent: int = 0
    amount: str = "0.00"


class CartAddIn(BaseModel):
    sku_id: int = Field(gt=0, description="SKU id")
    qty: int = Field(default=1, ge=1, le=99, description="数量 1-99")


class CartUpdateIn(BaseModel):
    qty: int = Field(ge=1, le=99, description="数量 1-99")


class AddressIn(BaseModel):
    receiver: str = Field(min_length=1, max_length=32)
    phone: str = Field(min_length=6, max_length=20)
    province: str = Field(min_length=1, max_length=32)
    city: str = Field(min_length=1, max_length=32)
    district: str = Field(default="", max_length=32)
    detail: str = Field(min_length=1, max_length=120)
    is_default: bool = False


class AddressOut(BaseModel):
    id: int
    receiver: str
    phone: str
    province: str
    city: str
    district: str
    detail: str
    is_default: bool


class OrderItemOut(BaseModel):
    sku_id: int
    sku_code: str
    title: str
    price_cent: int
    price: str
    qty: int
    amount_cent: int
    amount: str


class OrderOut(BaseModel):
    order_no: str
    status: str
    amount_cent: int
    amount: str
    address: str
    remark: str
    items: list[OrderItemOut] = []
    created_at: dt.datetime | None = None
    paid_at: dt.datetime | None = None
    cancelled_at: dt.datetime | None = None


class OrderCreateIn(BaseModel):
    # 不传则用「默认地址」；既没传也没有默认地址 → 422「请先添加收货地址」
    address_id: int | None = Field(default=None, gt=0, description="收货地址 id（必须是自己的）；不传走默认地址")
    remark: str = Field(default="", max_length=200)


class OrderPageOut(BaseModel):
    items: list[OrderOut]
    total: int
    page: int
    size: int
