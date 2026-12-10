"""订单契约测试：金额、库存、幂等、状态机。"""
from __future__ import annotations

import random


def _k87(client) -> dict:
    r = client.get("/api/v1/products", params={"q": "键盘"})
    pid = r.json()["data"]["items"][0]["id"]
    return client.get(f"/api/v1/products/{pid}").json()["data"]


def _stock(client, code="K87-BLK") -> int:
    return next(s for s in _k87(client)["skus"] if s["sku_code"] == code)["stock"]


def _add(client, auth, qty=2):
    sku = next(s for s in _k87(client)["skus"] if s["sku_code"] == "K87-BLK")
    r = client.post("/api/v1/cart/items", headers=auth, json={"sku_id": sku["id"], "qty": qty})
    assert r.status_code == 200, r.text


def test_create_order_amount_and_stock(client, auth, address_id):
    before = _stock(client)
    _add(client, auth, 2)
    r = client.post("/api/v1/orders", headers=auth, json={"address_id": address_id})
    assert r.status_code == 201, r.text
    o = r.json()["data"]
    assert o["amount_cent"] == 79800 and o["amount"] == "798.00"
    assert o["status"] == "CREATED"
    assert _stock(client) == before - 2
    # 下单后购物车清空
    assert client.get("/api/v1/cart", headers=auth).json()["data"]["total_qty"] == 0


def test_idempotency_key_returns_same_order(client, auth, address_id):
    _add(client, auth, 1)
    key = f"t-{random.randint(1000, 9999)}"
    h = dict(auth); h["Idempotency-Key"] = key
    first = client.post("/api/v1/orders", headers=h, json={"address_id": address_id})
    second = client.post("/api/v1/orders", headers=h, json={"address_id": address_id})
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["data"]["order_no"] == second.json()["data"]["order_no"]


def test_address_must_exist(client, auth):
    _add(client, auth, 1)
    r = client.post("/api/v1/orders", headers=auth, json={"address_id": 999999})
    assert r.status_code == 404
    assert r.json()["code"] == "ADDRESS_NOT_FOUND"


def test_empty_cart_cannot_order(client, auth, address_id):
    r = client.post("/api/v1/orders", headers=auth, json={"address_id": address_id})
    assert r.status_code == 409
    assert r.json()["code"] == "CART_EMPTY"


def test_pay_then_cancel_state_machine(client, auth, address_id):
    _add(client, auth, 2)
    no = client.post("/api/v1/orders", headers=auth, json={"address_id": address_id}).json()["data"]["order_no"]
    assert client.post(f"/api/v1/orders/{no}/pay", headers=auth).json()["data"]["status"] == "PAID"
    # 重复支付幂等
    assert client.post(f"/api/v1/orders/{no}/pay", headers=auth).status_code == 200
    assert client.post(f"/api/v1/orders/{no}/cancel", headers=auth).json()["data"]["status"] == "CANCELLED"
    r = client.post(f"/api/v1/orders/{no}/cancel", headers=auth)
    assert r.status_code == 409 and r.json()["code"] == "ORDER_STATE_INVALID"


def test_cancel_restores_stock(client, auth, address_id):
    before = _stock(client)
    _add(client, auth, 2)
    no = client.post("/api/v1/orders", headers=auth, json={"address_id": address_id}).json()["data"]["order_no"]
    assert _stock(client) == before - 2
    client.post(f"/api/v1/orders/{no}/cancel", headers=auth)
    assert _stock(client) == before


def test_order_isolated_between_users(client, auth, address_id):
    """别人的订单不可见：换一个账号查同一单号必须 404。"""
    _add(client, auth, 1)
    no = client.post("/api/v1/orders", headers=auth, json={"address_id": address_id}).json()["data"]["order_no"]
    r = client.post("/api/v1/auth/login", json={"username": "tester", "password": "test123"})
    other = {"Authorization": f"Bearer {r.json()['data']['token']}"}
    assert client.get(f"/api/v1/orders/{no}", headers=other).status_code == 404


def test_order_uses_default_address_when_omitted(client, auth):
    """不传 address_id → 用 demo 的默认地址，一样能下单。"""
    _add(client, auth, 1)
    r = client.post("/api/v1/orders", headers=auth, json={})
    assert r.status_code == 201, r.text
    assert "深圳市" in r.json()["data"]["address"]


def test_order_without_any_address_422(client):
    """新用户没有地址直接下单 → 422 且文案可直接给用户看。"""
    username = f"noaddr{random.randint(10000, 99999)}"
    client.post("/api/v1/auth/register",
                json={"username": username, "password": "123456", "email": f"{username}@example.com"})
    tk = client.post("/api/v1/auth/login",
                     json={"username": username, "password": "123456"}).json()["data"]["token"]
    h = {"Authorization": f"Bearer {tk}"}
    _add(client, h, 1)
    r = client.post("/api/v1/orders", headers=h, json={})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "ADDRESS_REQUIRED" and "请先添加收货地址" in body["message"]


def test_ship_complete_state_machine(client, auth, address_id):
    """CREATED → PAID → SHIPPED → COMPLETED；跳过发货确认收货必须 409。"""
    _add(client, auth, 1)
    no = client.post("/api/v1/orders", headers=auth, json={"address_id": address_id}).json()["data"]["order_no"]

    assert client.post(f"/api/v1/orders/{no}/complete", headers=auth).json()["code"] == "ORDER_STATE_INVALID"
    assert client.post(f"/api/v1/orders/{no}/ship", headers=auth).json()["code"] == "ORDER_STATE_INVALID"

    client.post(f"/api/v1/orders/{no}/pay", headers=auth)
    assert client.post(f"/api/v1/orders/{no}/ship", headers=auth).json()["data"]["status"] == "SHIPPED"
    assert client.post(f"/api/v1/orders/{no}/complete", headers=auth).json()["data"]["status"] == "COMPLETED"

    # 已完成后不能再取消
    r = client.post(f"/api/v1/orders/{no}/cancel", headers=auth)
    assert r.status_code == 409
