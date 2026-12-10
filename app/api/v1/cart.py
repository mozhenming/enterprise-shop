"""购物车路由。

关键语义（接口文档与测试都按这条走）：
- `GET /cart` 不带 token → 200 空车；带无效 token → 401。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.deps import current_user, optional_user
from ...db.session import get_db
from ...models import User
from ...schemas.common import Envelope, ok
from ...schemas.shop import CartAddIn, CartOut, CartUpdateIn
from ...services import cart_service

router = APIRouter(prefix="/cart", tags=["购物车"])


@router.get("", response_model=Envelope[CartOut],
            summary="查看购物车（游客返 200 空车；无效/已登出 token 返 401）")
def view(user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    if user is None:
        return ok(cart_service.guest_view())
    return ok(cart_service.view(db, user))


@router.post("/items", response_model=Envelope[CartOut], summary="加入购物车（重复加购累加数量）")
def add(body: CartAddIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(cart_service.add(db, user, sku_id=body.sku_id, qty=body.qty), "已加入购物车")


@router.patch("/items/{item_id}", response_model=Envelope[CartOut], summary="修改购物车条目数量（1-99）")
def update(item_id: int, body: CartUpdateIn, user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    return ok(cart_service.update_qty(db, user, item_id=item_id, qty=body.qty))


@router.delete("/items/{item_id}", response_model=Envelope[CartOut], summary="移除购物车条目")
def remove(item_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(cart_service.remove(db, user, item_id=item_id), "已移除")
