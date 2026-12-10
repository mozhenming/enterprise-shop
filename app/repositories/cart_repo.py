"""购物车与地址仓储。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Address, Cart, CartItem


def cart_of(db: Session, user_id: int) -> Cart | None:
    return db.scalar(select(Cart).where(Cart.user_id == user_id))


def ensure_cart(db: Session, user_id: int) -> Cart:
    c = cart_of(db, user_id)
    if not c:
        c = Cart(user_id=user_id)
        db.add(c)
        db.flush()
    return c


def items_of(db: Session, cart_id: int) -> list[CartItem]:
    return list(db.scalars(select(CartItem).where(CartItem.cart_id == cart_id).order_by(CartItem.id)))


def item_by_sku(db: Session, cart_id: int, sku_id: int) -> CartItem | None:
    return db.scalar(select(CartItem).where(CartItem.cart_id == cart_id, CartItem.sku_id == sku_id))


def item_by_id(db: Session, cart_id: int, item_id: int) -> CartItem | None:
    return db.scalar(select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart_id))


def add_item(db: Session, cart_id: int, sku_id: int, qty: int) -> CartItem:
    it = CartItem(cart_id=cart_id, sku_id=sku_id, qty=qty)
    db.add(it)
    db.flush()
    return it


def addresses_of(db: Session, user_id: int) -> list[Address]:
    return list(db.scalars(select(Address).where(Address.user_id == user_id).order_by(Address.id)))


def address_of(db: Session, user_id: int, address_id: int) -> Address | None:
    return db.scalar(select(Address).where(Address.id == address_id, Address.user_id == user_id))


def default_address(db: Session, user_id: int) -> Address | None:
    return db.scalar(select(Address).where(Address.user_id == user_id, Address.is_default == 1))
