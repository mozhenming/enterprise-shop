"""端到端自测：一条命令验证"注册 → 登录 → 加购 → 下单 → 支付 → 取消"全链路与关键边界。

跑法：
    python scripts/selftest.py                      # 默认打 http://127.0.0.1:8700
    python scripts/selftest.py --base http://127.0.0.1:8701

设计原则：
- 只依赖 httpx，不 import 被测应用的任何模块（黑盒，换实现也能用）；
- 每条断言写清"验什么"，失败信息带状态码与响应片段，便于直接定位；
- 离开时把造的数据清掉（取消订单回补库存、不删用户——保留可追溯）。
"""
from __future__ import annotations

import argparse
import random
import sys

import httpx

PASS, FAIL = [], []


def check(name: str, cond: bool, detail: str = ""):
    (PASS if cond else FAIL).append(name)
    print(("  ✓ " if cond else "  ✗ ") + name + (f"  [{detail}]" if (detail and not cond) else ""))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8700")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    c = httpx.Client(base_url=base, timeout=15, trust_env=False)

    print(f"自测目标：{base}\n")

    # ---------- 0. 探活 ----------
    r = c.get("/api/v1/health")
    check("健康检查 200", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
    check("健康检查 code=0", (r.json() or {}).get("code") == 0)
    r = c.get("/api/v1/meta")
    counts = (r.json().get("data") or {}).get("counts") or {}
    check("meta 数据规模：8 个 SPU", counts.get("products") == 8, str(counts))

    # ---------- 1. 商品与分页边界 ----------
    r = c.get("/api/v1/categories")
    cats = r.json()["data"]
    check("分类 3 个", len(cats) == 3, str(len(cats)))

    r = c.get("/api/v1/products", params={"size": 50})
    data = r.json()["data"]
    check("商品列表 size=50 合法", r.status_code == 200)
    check("商品总数 8", data["total"] == 8, str(data["total"]))

    r = c.get("/api/v1/products", params={"size": 51})
    check("size=51 → 422", r.status_code == 422, str(r.status_code))
    r = c.get("/api/v1/products", params={"page": 0})
    check("page=0 → 422", r.status_code == 422, str(r.status_code))

    r = c.get("/api/v1/products", params={"q": "键盘"})
    titles = [p["title"] for p in r.json()["data"]["items"]]
    check("搜索『键盘』命中机械键盘 K87", any("K87" in t for t in titles), str(titles))
    r = c.get("/api/v1/products", params={"q": "%"})
    check("搜索『%』被转义（不返回全表）", r.json()["data"]["total"] == 0,
          str(r.json()["data"]["total"]))

    r = c.get("/api/v1/products/1")
    p1 = r.json()["data"]
    check("商品 1 = 机械键盘 K87 且单价 39900 分", p1["title"].startswith("机械键盘") and p1["price_cent"] == 39900,
          f'{p1["title"]} {p1["price_cent"]}')
    check("K87 有 2 个 SKU", len(p1["skus"]) == 2, str(len(p1["skus"])))
    k87 = next(s for s in p1["skus"] if s["sku_code"] == "K87-BLK")
    stock_before = k87["stock"]

    # ---------- 2. 注册 / 登录 ----------
    user = "selftest" + str(random.randint(10000, 99999))
    r = c.post("/api/v1/auth/register", json={"username": user, "password": "123456",
                                              "email": f"{user}@example.com"})
    check("注册新账号 → 201", r.status_code == 201, f"{r.status_code} {r.text[:120]}")
    r = c.post("/api/v1/auth/register", json={"username": user, "password": "123456",
                                              "email": f"{user}2@example.com"})
    check("重复用户名 → 409 USERNAME_TAKEN",
          r.status_code == 409 and r.json()["code"] == "USERNAME_TAKEN", r.text[:120])

    r = c.post("/api/v1/auth/login", json={"username": user, "password": "wrong-pass"})
    body = r.json()
    check("错密码 → 401 且文案含『用户名或密码错误』",
          r.status_code == 401 and "用户名或密码错误" in body.get("message", ""), r.text[:140])
    check("错密码 → 归因可判为账号问题（code=AUTH_INVALID_CREDENTIALS）",
          body.get("code") == "AUTH_INVALID_CREDENTIALS", str(body.get("code")))

    r = c.post("/api/v1/auth/login", json={"username": "demo", "password": "demo123"})
    check("seed 账号 demo/demo123 可登录", r.status_code == 200, r.text[:120])
    token = r.json()["data"]["token"]
    auth = {"Authorization": "Bearer " + token}

    r = c.get("/api/v1/auth/me", headers=auth)
    check("/auth/me 返回 demo", r.json()["data"]["username"] == "demo")

    # ---------- 3. 购物车三身份语义（本项目最关键的约定） ----------
    r = c.get("/api/v1/cart")
    check("游客不带 token → 200 空车", r.status_code == 200 and r.json()["data"]["total_qty"] == 0,
          f"{r.status_code} {r.text[:120]}")
    r = c.get("/api/v1/cart", headers={"Authorization": "Bearer forged-token-xxx"})
    check("伪造 token → 401（不能当游客放过）", r.status_code == 401, str(r.status_code))
    r = c.get("/api/v1/orders", headers={"Authorization": "Bearer forged-token-xxx"})
    check("订单接口伪造 token → 401", r.status_code == 401, str(r.status_code))
    r = c.get("/api/v1/cart", headers=auth)
    check("登录后购物车 200", r.status_code == 200)
    # 清空历史残留（自测可能被重复执行，购物车里不该带上次的商品）
    for it in r.json()["data"]["items"]:
        c.delete(f"/api/v1/cart/items/{it['id']}", headers=auth)
    r = c.get("/api/v1/cart", headers=auth)
    check("购物车起点为空", r.json()["data"]["total_qty"] == 0)

    # ---------- 4. 加购与金额 ----------
    r = c.post("/api/v1/cart/items", headers=auth, json={"sku_id": k87["id"], "qty": 2})
    cart = r.json()["data"]
    check("加购 2 件 K87 → 金额 79800 分 / ¥798.00",
          cart["amount_cent"] == 79800 and cart["amount"] == "798.00",
          f'{cart["amount_cent"]} {cart["amount"]}')

    r = c.post("/api/v1/cart/items", headers=auth, json={"sku_id": k87["id"], "qty": 1})
    check("重复加购累加数量 → 3 件", r.json()["data"]["total_qty"] == 3, str(r.json()["data"]["total_qty"]))
    item_id = r.json()["data"]["items"][0]["id"]

    r = c.patch(f"/api/v1/cart/items/{item_id}", headers=auth, json={"qty": 100})
    check("购物车数量 100 → 422（上限 99）", r.status_code == 422, str(r.status_code))
    r = c.get("/api/v1/cart", headers=auth)
    item_id = r.json()["data"]["items"][0]["id"]
    r = c.patch(f"/api/v1/cart/items/{item_id}", headers=auth, json={"qty": 2})
    check("改回 2 件 → 金额回到 79800 分", r.json()["data"]["amount_cent"] == 79800)

    r = c.post("/api/v1/cart/items", headers=auth, json={"sku_id": 1, "qty": 999})
    check("加购超上限 → 422（qty 1-99）", r.status_code == 422, str(r.status_code))

    # ---------- 5. 地址与下单 ----------
    r = c.get("/api/v1/addresses", headers=auth)
    addrs = r.json()["data"]
    check("demo 预置 1 个默认地址", len(addrs) == 1 and addrs[0]["is_default"] is True, str(len(addrs)))
    addr_id = addrs[0]["id"]

    r = c.post("/api/v1/orders", headers=auth, json={"address_id": 99999})
    check("用别人的/不存在的地址下单 → 404", r.status_code == 404, str(r.status_code))

    key = "selftest-" + str(random.randint(10000, 99999))
    h = dict(auth); h["Idempotency-Key"] = key
    r = c.post("/api/v1/orders", headers=h, json={"address_id": addr_id, "remark": "自测"})
    check("下单 → 201", r.status_code == 201, f"{r.status_code} {r.text[:140]}")
    order = r.json()["data"]
    check("订单金额 79800 分 / ¥798.00",
          order["amount_cent"] == 79800 and order["amount"] == "798.00", order["amount"])
    check("订单初始状态 CREATED", order["status"] == "CREATED", order["status"])
    order_no = order["order_no"]

    r = c.post("/api/v1/orders", headers=h, json={"address_id": addr_id, "remark": "自测"})
    check("同 Idempotency-Key 重复提交 → 200 且同单号",
          r.status_code == 200 and r.json()["data"]["order_no"] == order_no,
          f'{r.status_code} {r.json()["data"].get("order_no")}')

    r = c.get("/api/v1/products/1")
    stock_after = next(s for s in r.json()["data"]["skus"] if s["sku_code"] == "K87-BLK")["stock"]
    check(f"库存真扣减 {stock_before}→{stock_after}（-2）", stock_after == stock_before - 2,
          f"{stock_before} -> {stock_after}")

    r = c.get("/api/v1/cart", headers=auth)
    check("下单后购物车清空", r.json()["data"]["total_qty"] == 0)

    # ---------- 6. 支付 / 取消 / 状态机 ----------
    r = c.post(f"/api/v1/orders/{order_no}/pay", headers=auth)
    check("支付 → PAID", r.json()["data"]["status"] == "PAID", r.text[:120])
    r = c.post(f"/api/v1/orders/{order_no}/pay", headers=auth)
    check("重复支付幂等 → 仍 PAID 且 200", r.status_code == 200 and r.json()["data"]["status"] == "PAID")

    r = c.post(f"/api/v1/orders/{order_no}/cancel", headers=auth)
    check("取消已支付订单 → CANCELLED", r.json()["data"]["status"] == "CANCELLED")
    r = c.post(f"/api/v1/orders/{order_no}/cancel", headers=auth)
    check("已取消再取消 → 409", r.status_code == 409, str(r.status_code))

    r = c.get("/api/v1/products/1")
    stock_restored = next(s for s in r.json()["data"]["skus"] if s["sku_code"] == "K87-BLK")["stock"]
    check(f"取消回补库存 {stock_after}→{stock_restored}", stock_restored == stock_before,
          f"{stock_after} -> {stock_restored}")

    # ---------- 7. 缺货与超卖 ----------
    def find(title_kw: str) -> dict:
        """按标题搜商品，避免把商品 id 写死（种子顺序变了也不该让自测失效）。"""
        rr = c.get("/api/v1/products", params={"q": title_kw, "size": 50})
        assert rr.json()["data"]["items"], f"搜不到商品：{title_kw}"
        return rr.json()["data"]["items"][0]

    mon = c.get(f"/api/v1/products/{find('显示器')['id']}").json()["data"]
    check("4K 显示器总库存 0", mon["total_stock"] == 0, str(mon["total_stock"]))
    r = c.post("/api/v1/cart/items", headers=auth,
               json={"sku_id": mon["skus"][0]["id"], "qty": 1})
    check("加购售罄商品 → 409 STOCK_NOT_ENOUGH",
          r.status_code == 409 and r.json()["code"] == "STOCK_NOT_ENOUGH", r.text[:140])

    bag = c.get(f"/api/v1/products/{find('双肩包')['id']}").json()["data"]
    bag_stock = bag["skus"][0]["stock"]
    r = c.post("/api/v1/cart/items", headers=auth,
               json={"sku_id": bag["skus"][0]["id"], "qty": bag_stock + 1})
    check(f"加购超过剩余库存（{bag_stock} 件买 {bag_stock + 1}）→ 409", r.status_code == 409, r.text[:140])

    # ---------- 8. 登出真失效 ----------
    r = c.post("/api/v1/auth/logout", headers=auth)
    check("登出 200", r.status_code == 200, r.text[:120])
    r = c.get("/api/v1/auth/me", headers=auth)
    check("登出后旧 token → 401", r.status_code == 401, str(r.status_code))
    r = c.get("/api/v1/cart", headers=auth)
    check("登出后购物车请求 → 401（不是游客空车）", r.status_code == 401, str(r.status_code))
    r = c.get("/api/v1/cart")
    check("登出后游客请求 → 200 空车", r.status_code == 200)

    # ---------- 8.5 默认地址 + 发货/完成状态机 ----------
    # 上一段把 token 登出了，这里重新登录拿一把新钥匙
    r = c.post("/api/v1/auth/login", json={"username": "demo", "password": "demo123"})
    auth = {"Authorization": "Bearer " + r.json()["data"]["token"]}
    r = c.post("/api/v1/cart/items", headers=auth, json={"sku_id": k87["id"], "qty": 1})
    r = c.post("/api/v1/orders", headers=auth, json={"remark": "不传 address_id，走默认地址"})
    check("不传 address_id → 用默认地址下单 201", r.status_code == 201, f"{r.status_code} {r.text[:140]}")
    order2 = r.json()["data"]
    check("默认地址快照含『深圳市』", "深圳市" in order2["address"], order2["address"])
    no2 = order2["order_no"]

    r = c.post(f"/api/v1/orders/{no2}/complete", headers=auth)
    check("未发货直接确认收货 → 409", r.status_code == 409 and r.json()["code"] == "ORDER_STATE_INVALID",
          r.text[:120])
    r = c.post(f"/api/v1/orders/{no2}/ship", headers=auth)
    check("未支付直接发货 → 409", r.status_code == 409, str(r.status_code))

    c.post(f"/api/v1/orders/{no2}/pay", headers=auth)
    r = c.post(f"/api/v1/orders/{no2}/ship", headers=auth)
    check("支付后发货 → SHIPPED", r.json()["data"]["status"] == "SHIPPED", r.text[:120])
    r = c.post(f"/api/v1/orders/{no2}/complete", headers=auth)
    check("发货后确认收货 → COMPLETED", r.json()["data"]["status"] == "COMPLETED", r.text[:120])
    r = c.post(f"/api/v1/orders/{no2}/cancel", headers=auth)
    check("已完成订单不能取消 → 409", r.status_code == 409, str(r.status_code))

    # 新用户没有任何地址 → 下单 422「请先添加收货地址」
    noaddr = "noaddr" + str(random.randint(10000, 99999))
    c.post("/api/v1/auth/register", json={"username": noaddr, "password": "123456",
                                          "email": f"{noaddr}@example.com"})
    tk2 = c.post("/api/v1/auth/login", json={"username": noaddr, "password": "123456"}).json()["data"]["token"]
    h2 = {"Authorization": "Bearer " + tk2}
    c.post("/api/v1/cart/items", headers=h2, json={"sku_id": k87["id"], "qty": 1})
    r = c.post("/api/v1/orders", headers=h2, json={})
    check("无地址下单 → 422 且文案『请先添加收货地址』",
          r.status_code == 422 and "请先添加收货地址" in r.json().get("message", ""), r.text[:140])

    # ---------- 9. 其它 ----------
    r = c.get("/docs")
    check("/docs（Swagger）可访问", r.status_code == 200, str(r.status_code))
    r = c.get("/openapi.json")
    paths = (r.json() or {}).get("paths", {})
    ops = sum(len(ops_map) for ops_map in paths.values())
    check(f"OpenAPI 接口数 ≥ 22（操作 {ops} 个 / 路径 {len(paths)} 条）", ops >= 22,
          f"ops={ops} paths={len(paths)}")
    r = c.get("/")
    check("店面首页可访问", r.status_code == 200 and "星辰商城" in r.text)

    total = len(PASS) + len(FAIL)
    print(f"\n结果：{len(PASS)}/{total} 通过")
    if FAIL:
        print("失败项：")
        for f in FAIL:
            print("  - " + f)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
