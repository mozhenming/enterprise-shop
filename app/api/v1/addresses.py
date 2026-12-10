"""收货地址路由（全部要求登录）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.deps import current_user
from ...db.session import get_db
from ...models import User
from ...schemas.common import Envelope, ok
from ...schemas.shop import AddressIn, AddressOut
from ...services import address_service

router = APIRouter(prefix="/addresses", tags=["收货地址"])


@router.get("", response_model=Envelope[list[AddressOut]], summary="我的地址列表")
def list_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(address_service.list_addresses(db, user))


@router.post("", response_model=Envelope[AddressOut], status_code=201, summary="新增地址（is_default=true 会取消其他默认）")
def create(body: AddressIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(address_service.create(db, user, body.model_dump()), "已保存")


@router.put("/{address_id}", response_model=Envelope[AddressOut], summary="修改地址")
def update(address_id: int, body: AddressIn, user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    return ok(address_service.update(db, user, address_id, body.model_dump()))


@router.delete("/{address_id}", summary="删除地址")
def delete(address_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(address_service.delete(db, user, address_id), "已删除")
