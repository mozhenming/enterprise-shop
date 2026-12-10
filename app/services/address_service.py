"""地址服务：新增/修改/删除/设为默认。

默认地址只有一条：设某条为默认时，把该用户其他地址的 is_default 清零。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..core.errors import AppError
from ..models import Address, User
from ..repositories import cart_repo


def _out(a: Address) -> dict:
    return {"id": a.id, "receiver": a.receiver, "phone": a.phone, "province": a.province,
            "city": a.city, "district": a.district, "detail": a.detail, "is_default": bool(a.is_default)}


def list_addresses(db: Session, user: User) -> list[dict]:
    return [_out(a) for a in cart_repo.addresses_of(db, user.id)]


def _clear_default(db: Session, user_id: int) -> None:
    for a in cart_repo.addresses_of(db, user_id):
        a.is_default = 0


def create(db: Session, user: User, data: dict) -> dict:
    if data.get("is_default"):
        _clear_default(db, user.id)
    a = Address(user_id=user.id, receiver=data["receiver"], phone=data["phone"],
                province=data["province"], city=data["city"], district=data.get("district", ""),
                detail=data["detail"], is_default=1 if data.get("is_default") else 0)
    db.add(a)
    db.commit()
    db.refresh(a)
    return _out(a)


def update(db: Session, user: User, address_id: int, data: dict) -> dict:
    a = cart_repo.address_of(db, user.id, address_id)
    if not a:
        raise AppError("ADDRESS_NOT_FOUND", f"收货地址 {address_id} 不存在", status=404,
                       hint="GET /api/v1/addresses 查看自己的地址列表")
    if data.get("is_default"):
        _clear_default(db, user.id)
    for k in ("receiver", "phone", "province", "city", "district", "detail"):
        if k in data and data[k] is not None:
            setattr(a, k, data[k])
    if "is_default" in data:
        a.is_default = 1 if data["is_default"] else 0
    db.commit()
    db.refresh(a)
    return _out(a)


def delete(db: Session, user: User, address_id: int) -> dict:
    a = cart_repo.address_of(db, user.id, address_id)
    if not a:
        raise AppError("ADDRESS_NOT_FOUND", f"收货地址 {address_id} 不存在", status=404,
                       hint="刷新地址列表后重试")
    db.delete(a)
    db.commit()
    return {"deleted": address_id}
