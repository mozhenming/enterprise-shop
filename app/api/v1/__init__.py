"""v1 路由聚合：main.py 只挂一次 /api/v1。"""
from fastapi import APIRouter

from . import addresses, auth, cart, catalog, health, orders

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(catalog.router)
api_router.include_router(cart.router)
api_router.include_router(addresses.router)
api_router.include_router(orders.router)
