"""认证契约测试：注册 / 登录 / 登出 / 令牌失效。"""
from __future__ import annotations

import random


def test_register_and_login(client):
    u = f"t{random.randint(10000, 99999)}"
    r = client.post("/api/v1/auth/register",
                    json={"username": u, "password": "123456", "email": f"{u}@example.com"})
    assert r.status_code == 201, r.text
    assert r.json()["data"]["username"] == u

    r = client.post("/api/v1/auth/login", json={"username": u, "password": "123456"})
    assert r.status_code == 200
    assert r.json()["data"]["token"]


def test_duplicate_username_conflict(client):
    r = client.post("/api/v1/auth/register",
                    json={"username": "demo", "password": "123456", "email": "other@example.com"})
    assert r.status_code == 409
    assert r.json()["code"] == "USERNAME_TAKEN"


def test_wrong_password_message(client):
    r = client.post("/api/v1/auth/login", json={"username": "demo", "password": "bad-pass"})
    assert r.status_code == 401
    body = r.json()
    assert body["code"] == "AUTH_INVALID_CREDENTIALS"
    # 文案是"测试数据问题"归因的依据，被改坏会导致归因误判
    assert "用户名或密码错误" in body["message"]
    assert body["hint"]


def test_me_requires_token(client):
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert r.json()["code"] == "AUTH_REQUIRED"


def test_logout_invalidates_token(client):
    login = client.post("/api/v1/auth/login", json={"username": "tester", "password": "test123"})
    tok = login.json()["data"]["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 200
    r = client.get("/api/v1/auth/me", headers=h)
    assert r.status_code == 401
    assert r.json()["code"] == "AUTH_TOKEN_INVALID"
