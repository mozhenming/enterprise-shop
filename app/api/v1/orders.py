"""订单路由：下单（幂等）/ 列表 / 详情 / 支付 / 取消。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from ...core.config import settings
from ...core.deps import current_user
from ...db.session import get_db
from ...models import User
from ...schemas.common import Envelope, ok, ok_response
from ...schemas.shop import OrderCreateIn, OrderOut, OrderPageOut
from ...services import order_service

router = APIRouter(prefix="/orders", tags=["订单"])


@router.post("", response_model=Envelope[OrderOut], summary="购物车结算下单（带 Idempotency-Key 可防重复提交）")
def create(
    body: OrderCreateIn,
    idempotency_key: str = Header(default="", alias="Idempotency-Key",
                                  description="同一用户同一把钥匙重复提交只产生一张订单"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    data, replay = order_service.create_from_cart(
        db, user, address_id=body.address_id, remark=body.remark, idempotency_key=idempotency_key.strip())
    # 首次下单 201；幂等重放 200（同单号），调用方可用状态码区分
    return ok_response(data, "重复提交，返回已创建订单" if replay else "下单成功",
                       status=200 if replay else 201)


@router.get("", summary="我的订单列表（可按状态筛选、分页）")
def list_orders(
    status: str = Query(default="", description="CREATED/PAID/SHIPPED/COMPLETED/CANCELLED"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=10, ge=1, le=settings.page_size_max),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return ok(order_service.list_orders(db, user, status=status, page=page, size=size))


@router.get("/{order_no}", response_model=Envelope[OrderOut], summary="订单详情（只能看自己的）")
def detail(order_no: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(order_service.detail(db, user, order_no))


@router.post("/{order_no}/pay", response_model=Envelope[OrderOut], summary="模拟支付（CREATED → PAID；重复支付幂等）")
def pay(order_no: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(order_service.pay(db, user, order_no), "支付成功")


@router.post("/{order_no}/cancel", response_model=Envelope[OrderOut], summary="取消订单并回补库存（已取消再取消 409）")
def cancel(order_no: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(order_service.cancel(db, user, order_no), "已取消")


@router.post("/{order_no}/ship", response_model=Envelope[OrderOut], summary="发货（PAID → SHIPPED；非法迁移 409）")
def ship(order_no: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(order_service.ship(db, user, order_no), "已发货")


@router.post("/{order_no}/complete", response_model=Envelope[OrderOut], summary="确认收货（SHIPPED → COMPLETED；非法迁移 409）")
def complete(order_no: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ok(order_service.complete(db, user, order_no), "已完成")
