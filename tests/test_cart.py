"""购物车契约测试：三身份语义、金额、数量边界。"""
from __future__ import annotations


def _sku(client, code="K87-BLK") -> dict:
    r = client.get("/api/v1/products", params={"q": "键盘"})
    pid = r.json()["data"]["items"][0]["id"]
    d = client.get(f"/api/v1/products/{pid}").json()["data"]
    return next(s for s in d["skus"] if s["sku_code"] == code)


def test_guest_cart_is_empty_200(client):
    r = client.get("/api/v1/cart")
    assert r.status_code == 200
    assert r.json()["data"] == {"items": [], "total_qty": 0, "amount_cent": 0, "amount": "0.00"}


def test_invalid_token_is_401_not_guest(client):
    """这条是本项目最容易被写错的地方：无效 token 绝不能降级成游客。"""
    r = client.get("/api/v1/cart", headers={"Authorization": "Bearer deadbeef"})
    assert r.status_code == 401
    assert r.json()["code"] == "AUTH_TOKEN_INVALID"


def test_add_and_amount(client, auth):
    sku = _sku(client)
    r = client.post("/api/v1/cart/items", headers=auth, json={"sku_id": sku["id"], "qty": 2})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["total_qty"] == 2
    assert data["amount_cent"] == 79800 and data["amount"] == "798.00"


def test_add_accumulates(client, auth):
    sku = _sku(client)
    client.post("/api/v1/cart/items", headers=auth, json={"sku_id": sku["id"], "qty": 1})
    r = client.post("/api/v1/cart/items", headers=auth, json={"sku_id": sku["id"], "qty": 2})
    assert r.json()["data"]["total_qty"] == 3


def test_qty_upper_bound(client, auth):
    sku = _sku(client)
    client.post("/api/v1/cart/items", headers=auth, json={"sku_id": sku["id"], "qty": 2})
    item = client.get("/api/v1/cart", headers=auth).json()["data"]["items"][0]
    assert client.patch(f"/api/v1/cart/items/{item['id']}", headers=auth,
                        json={"qty": 100}).status_code == 422
    assert client.patch(f"/api/v1/cart/items/{item['id']}", headers=auth,
                        json={"qty": 99}).status_code in (200, 409)


def test_add_over_stock_409(client, auth):
    # 双肩包库存 3（种子数据），买 4 必须被拒
    r = client.get("/api/v1/products", params={"q": "双肩包"})
    pid = r.json()["data"]["items"][0]["id"]
    sku = client.get(f"/api/v1/products/{pid}").json()["data"]["skus"][0]
    r = client.post("/api/v1/cart/items", headers=auth,
                    json={"sku_id": sku["id"], "qty": sku["stock"] + 1})
    assert r.status_code == 409
    assert r.json()["code"] == "STOCK_NOT_ENOUGH"


def test_remove_item(client, auth):
    sku = _sku(client)
    client.post("/api/v1/cart/items", headers=auth, json={"sku_id": sku["id"], "qty": 1})
    item = client.get("/api/v1/cart", headers=auth).json()["data"]["items"][0]
    r = client.delete(f"/api/v1/cart/items/{item['id']}", headers=auth)
    assert r.status_code == 200
    assert r.json()["data"]["total_qty"] == 0
