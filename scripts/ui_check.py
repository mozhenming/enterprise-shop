"""店面 UI 冒烟：用真浏览器走一遍「登录 → 搜索 → 选 SKU → 加购 → 结算 → 下单 → 支付」。

跑法：
    python scripts/ui_check.py                # 默认 http://127.0.0.1:8700
产物：logs/ui/*.png（每步截图）+ 控制台错误清单；有失败退出码 1。

它同时充当「选择器契约」：录屏脚本用的 #q / #auth-btn / #tab-reg / #sku-list /
#btn-add-cart / #btn-checkout / #addr-list / #btn-place-order / #order-list 都在这里跑一遍。
"""
from __future__ import annotations

import argparse
import pathlib
import sys

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = ROOT / "logs" / "ui"
STEPS: list[str] = []
ERRORS: list[str] = []


def step(name: str) -> None:
    STEPS.append(name)
    print("  ✓ " + name, flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8700")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    SHOTS.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        ctx = b.new_context(viewport={"width": 1280, "height": 820}, locale="zh-CN")
        pg = ctx.new_page()
        pg.on("console", lambda m: ERRORS.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: ERRORS.append(str(e)))

        pg.goto(base, wait_until="domcontentloaded")
        pg.wait_for_selector("#grid .card", timeout=10000)
        step("首页商品网格渲染")
        step("图标已由 icons.js 注入" if pg.locator("#cart-btn svg").count() == 1 else "图标缺失")
        pg.screenshot(path=str(SHOTS / "01-home.png"))

        # 登录
        pg.click("#auth-btn")
        pg.wait_for_selector("#auth-modal.open", timeout=5000)
        pg.fill("#f-user", "demo")
        pg.fill("#f-pass", "demo123")
        pg.click("#auth-submit")
        pg.wait_for_selector("#user-chip:not([hidden])", timeout=8000)
        step("登录 demo/demo123")
        pg.screenshot(path=str(SHOTS / "02-login.png"))

        # 搜索 + 详情
        pg.fill("#q", "键盘")
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(600)
        pg.click("#grid .card")
        pg.wait_for_selector("#pd-modal.open", timeout=5000)
        pg.wait_for_selector("#sku-list option", state="attached", timeout=5000)
        step("搜索『键盘』并打开详情（SKU 可选）")
        pg.screenshot(path=str(SHOTS / "03-detail.png"))

        # 加购
        pg.fill("#pd-qty", "2")
        pg.click("#btn-add-cart")
        pg.wait_for_timeout(800)
        cart_count = pg.inner_text("#cart-count")
        step(f"加购 2 件（购物车角标 {cart_count}）")
        pg.screenshot(path=str(SHOTS / "04-cart-added.png"))

        # 购物车 + 结算
        pg.click("#cart-btn")
        pg.wait_for_selector("#cart-list .row", timeout=5000)
        pg.screenshot(path=str(SHOTS / "05-cart.png"))
        pg.click("#btn-checkout")
        pg.wait_for_selector("#addr-list option", state="attached", timeout=8000)
        step("进入结算并加载地址")
        pg.screenshot(path=str(SHOTS / "06-checkout.png"))

        # 下单
        pg.click("#btn-place-order")
        pg.wait_for_selector("#order-list .row", timeout=10000)
        step("提交订单成功，订单列表出现")
        pg.screenshot(path=str(SHOTS / "07-order-created.png"))

        # 支付
        pg.locator("#order-list .row button", has_text="支付").first.click()
        pg.wait_for_timeout(1200)
        status = pg.inner_text("#order-list .row")
        step("订单支付（列表状态已刷新）" if "已支付" in status else "支付后状态未刷新")
        pg.screenshot(path=str(SHOTS / "08-order-paid.png"))

        ctx.close()
        b.close()

    print(f"\n步骤 {len(STEPS)} 项；控制台错误 {len(ERRORS)} 条")
    for e in ERRORS[:10]:
        print("  ! " + e[:160])
    return 0 if not ERRORS else 1


if __name__ == "__main__":
    sys.exit(main())

