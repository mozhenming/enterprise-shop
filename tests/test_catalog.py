"""商品契约测试：分页边界、搜索转义、详情与 SKU、金额格式。"""
from __future__ import annotations


def test_list_default(client):
    r = client.get("/api/v1/products")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["total"] == 8
    assert data["page"] == 1 and data["size"] == 10


def test_size_upper_bound(client):
    assert client.get("/api/v1/products", params={"size": 50}).status_code == 200
    assert client.get("/api/v1/products", params={"size": 51}).status_code == 422


def test_page_lower_bound(client):
    assert client.get("/api/v1/products", params={"page": 0}).status_code == 422


def test_search_percent_is_escaped(client):
    """搜索框输入 % 不能被当作通配符返回全表。"""
    r = client.get("/api/v1/products", params={"q": "%"})
    assert r.json()["data"]["total"] == 0


def test_product_detail_price_and_skus(client):
    r = client.get("/api/v1/products", params={"q": "键盘"})
    pid = r.json()["data"]["items"][0]["id"]
    d = client.get(f"/api/v1/products/{pid}").json()["data"]
    assert d["price_cent"] == 39900 and d["price"] == "399.00"
    assert {s["sku_code"] for s in d["skus"]} == {"K87-BLK", "K87-RED"}


def test_product_not_found(client):
    r = client.get("/api/v1/products/99999")
    assert r.status_code == 404
    assert r.json()["code"] == "PRODUCT_NOT_FOUND"
