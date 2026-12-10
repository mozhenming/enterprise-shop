"""测试夹具：每个测试会话用一个独立的临时 SQLite 库，绝不碰开发库。

注意顺序：环境变量必须在 import app 之前设置（settings 是导入期读取的）。
"""
from __future__ import annotations

import os
import pathlib
import tempfile

import pytest

_TMP = pathlib.Path(tempfile.mkdtemp(prefix="shop-test-")) / "test.db"
os.environ["SHOP_ENV"] = "dev"
os.environ["SHOP_DATABASE_URL"] = f"sqlite:///{_TMP.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def token(client) -> str:
    r = client.post("/api/v1/auth/login", json={"username": "demo", "password": "demo123"})
    assert r.status_code == 200, r.text
    return r.json()["data"]["token"]


@pytest.fixture(scope="session")
def auth(token) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def address_id(client, auth) -> int:
    r = client.get("/api/v1/addresses", headers=auth)
    assert r.status_code == 200
    items = r.json()["data"]
    assert items, "种子数据应给 demo 预置一个默认地址"
    return items[0]["id"]


@pytest.fixture(autouse=True)
def clean_cart(client, auth):
    """每个用例开始前清空 demo 的购物车，避免用例之间互相污染。"""
    r = client.get("/api/v1/cart", headers=auth)
    for it in (r.json().get("data") or {}).get("items", []):
        client.delete(f"/api/v1/cart/items/{it['id']}", headers=auth)
    yield
