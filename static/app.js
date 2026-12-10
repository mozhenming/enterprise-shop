/* 星辰商城·企业版 店面脚本
 * 只做三件事：调 /api/v1、渲染、把用户操作翻译成接口调用。
 * 约定：金额一律按「分」从后端拿，展示时再格式化成元——前端不做任何金额加减。
 */
const API = "/api/v1";
const state = { token: localStorage.getItem("shop_token") || "", user: null,
                category: null, q: "", page: 1, size: 8, total: 0, cart: null, products: [] };

/* ---------------- 基础工具 ---------------- */
const $ = (id) => document.getElementById(id);
const yuan = (cent) => "¥" + (Number(cent || 0) / 100).toFixed(2);

function toast(msg, isErr = false) {
  const el = $("toast");
  el.textContent = msg;
  el.className = "toast show" + (isErr ? " err" : "");
  clearTimeout(el._t);
  el._t = setTimeout(() => { el.className = "toast"; }, 2200);
}

async function api(path, { method = "GET", body = null, auth = true, extraHeaders = {} } = {}) {
  const headers = { "Content-Type": "application/json", ...extraHeaders };
  if (auth && state.token) headers.Authorization = "Bearer " + state.token;
  const res = await fetch(API + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }
  if (!res.ok || (data && data.code !== 0 && data.code !== undefined)) {
    const msg = (data && (data.message || data.detail)) || ("请求失败：" + res.status);
    const hint = (data && data.hint) || "";
    const err = new Error(msg + (hint ? "｜" + hint : ""));
    err.status = res.status;
    throw err;
  }
  return data ? data.data : null;
}

/* ---------------- 图标（唯一来源 icons.js，模板里不写裸 svg） ---------------- */
function paintIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((el) => {
    if (el.dataset.painted) return;
    el.innerHTML = icon(el.dataset.icon, Number(el.dataset.size) || 16);
    el.dataset.painted = "1";
  });
}

/* ---------------- 弹层 ---------------- */
function openModal(id) { $(id).classList.add("open"); }
function closeModal(id) { $(id).classList.remove("open"); }
document.addEventListener("click", (e) => {
  const c = e.target.closest("[data-close]");
  if (c) closeModal(c.getAttribute("data-close"));
  if (e.target.classList && e.target.classList.contains("modal")) e.target.classList.remove("open");
});

/* ---------------- 登录态 ---------------- */
function renderAuth() {
  const logged = !!state.user;
  $("auth-btn").hidden = logged;
  $("logout-btn").hidden = !logged;
  $("user-chip").hidden = !logged;
  if (logged) $("user-chip").textContent = "你好，" + (state.user.nickname || state.user.username);
}

async function bootUser() {
  if (!state.token) { renderAuth(); return; }
  try {
    state.user = await api("/auth/me");
  } catch (e) {
    state.token = ""; localStorage.removeItem("shop_token"); state.user = null;
  }
  renderAuth();
}

async function logout() {
  try { await api("/auth/logout", { method: "POST" }); } catch (e) { /* 令牌可能已过期，忽略 */ }
  state.token = ""; state.user = null; localStorage.removeItem("shop_token");
  renderAuth(); refreshCart(); toast("已退出登录");
}

/* ---------------- 商品列表 ---------------- */
function catChip(id, name) {
  const b = document.createElement("button");
  b.className = "cat" + (state.category === id ? " on" : "");
  b.type = "button";
  b.textContent = name;
  b.onclick = () => { state.category = id; state.page = 1; loadCategories(); loadProducts(); };
  return b;
}

async function loadCategories() {
  try {
    const cats = await api("/categories", { auth: false });
    const box = $("cats");
    box.innerHTML = "";
    box.appendChild(catChip(null, "全部"));
    cats.forEach((c) => box.appendChild(catChip(c.id, c.name)));
  } catch (e) { toast("分类加载失败：" + e.message, true); }
}

function renderGrid() {
  const grid = $("grid");
  grid.innerHTML = "";
  if (!state.products.length) {
    grid.innerHTML = '<div class="empty">没有找到商品，换个关键词试试</div>';
    return;
  }
  state.products.forEach((p) => {
    const card = document.createElement("article");
    card.className = "card";
    card.innerHTML = `
      <div class="thumb" style="background:${p.cover_color}">${p.title.slice(0, 6)}</div>
      <div class="info">
        <div class="title">${p.title}</div>
        <div class="sub">${p.subtitle}</div>
        <div class="price">¥${p.price}</div>
        ${p.total_stock > 0 ? `<div class="sub">库存 ${p.total_stock} 件</div>`
                            : `<div class="soldout">已售罄</div>`}
      </div>`;
    card.onclick = () => openProduct(p.id);
    grid.appendChild(card);
  });
}

async function loadProducts() {
  const qs = new URLSearchParams({ page: state.page, size: state.size });
  if (state.q) qs.set("q", state.q);
  if (state.category) qs.set("category_id", state.category);
  try {
    const data = await api("/products?" + qs.toString(), { auth: false });
    state.products = data.items; state.total = data.total;
    renderGrid();
    $("list-meta").textContent = `共 ${data.total} 件商品`;
    $("page-info").textContent = `第 ${data.page} 页 / 共 ${Math.max(1, Math.ceil(data.total / data.size))} 页`;
    $("prev-page").disabled = data.page <= 1;
    $("next-page").disabled = data.page * data.size >= data.total;
  } catch (e) { toast("商品加载失败：" + e.message, true); }
}

/* ---------------- 商品详情 ---------------- */
async function openProduct(id) {
  try {
    const p = await api("/products/" + id, { auth: false });
    $("pd-title").textContent = p.title;
    $("pd-sub").textContent = p.subtitle;
    $("pd-price").textContent = "¥" + p.price;
    const stock = p.skus.reduce((s, x) => s + x.stock, 0);
    $("pd-stock").textContent = stock > 0 ? `可售 ${stock} 件` : "暂时缺货";
    const sel = $("sku-list");
    sel.innerHTML = "";
    p.skus.forEach((s) => {
      const o = document.createElement("option");
      o.value = s.id;
      o.textContent = `${s.title} · ${s.price} · 库存 ${s.stock}`;
      o.disabled = s.stock <= 0;
      sel.appendChild(o);
    });
    $("pd-qty").value = 1;
    $("btn-add-cart").disabled = stock <= 0;
    $("btn-add-cart").dataset.product = String(id);
    openModal("pd-modal");
  } catch (e) { toast("商品详情加载失败：" + e.message, true); }
}

async function addToCart() {
  if (!state.user) { openModal("auth-modal"); toast("先登录再加购"); return; }
  const skuId = Number($("sku-list").value);
  const qty = Math.max(1, Math.min(99, Number($("pd-qty").value) || 1));
  try {
    state.cart = await api("/cart/items", { method: "POST", body: { sku_id: skuId, qty } });
    closeModal("pd-modal");
    renderCart();
    toast("已加入购物车");
  } catch (e) { toast(e.message, true); }
}

/* ---------------- 购物车 ---------------- */
function renderCart() {
  const c = state.cart || { items: [], total_qty: 0, amount: "0.00" };
  $("cart-count").textContent = c.total_qty;
  $("cart-total").textContent = c.amount;
  $("checkout-total").textContent = c.amount;
  const box = $("cart-list");
  box.innerHTML = "";
  if (!c.items.length) { box.innerHTML = '<div class="empty">购物车还是空的</div>'; return; }
  c.items.forEach((it) => {
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML = `
      <div class="grow">
        <div>${it.title}</div>
        <div class="meta">${yuan(it.price_cent)} × ${it.qty} = ${yuan(it.amount_cent)}</div>
      </div>
      <div class="qty">
        <button type="button" data-act="minus" aria-label="减少数量">${icon("minus", 16)}</button>
        <span>${it.qty}</span>
        <button type="button" data-act="plus" aria-label="增加数量">${icon("plus", 16)}</button>
      </div>
      <button class="btn danger" type="button" data-act="del">${icon("trash", 16)} 移除</button>`;
    row.querySelector('[data-act="minus"]').onclick = () => changeQty(it.id, it.qty - 1);
    row.querySelector('[data-act="plus"]').onclick = () => changeQty(it.id, it.qty + 1);
    row.querySelector('[data-act="del"]').onclick = () => removeItem(it.id);
    box.appendChild(row);
  });
}

async function refreshCart() {
  try {
    state.cart = await api("/cart");   // 游客也能调：返回空车；带失效 token 会 401
    renderCart();
  } catch (e) {
    if (e.status === 401) { state.token = ""; state.user = null; localStorage.removeItem("shop_token"); renderAuth(); }
    state.cart = { items: [], total_qty: 0, amount: "0.00" };
    renderCart();
  }
}

async function changeQty(itemId, qty) {
  if (qty < 1) { return removeItem(itemId); }
  try { state.cart = await api("/cart/items/" + itemId, { method: "PATCH", body: { qty } }); renderCart(); }
  catch (e) { toast(e.message, true); }
}

async function removeItem(itemId) {
  try { state.cart = await api("/cart/items/" + itemId, { method: "DELETE" }); renderCart(); toast("已移除"); }
  catch (e) { toast(e.message, true); }
}

/* ---------------- 结算 ---------------- */
async function openCheckout() {
  if (!state.user) { openModal("auth-modal"); return; }
  if (!state.cart || !state.cart.items.length) { toast("购物车是空的，先加购", true); return; }
  closeModal("cart-modal");
  $("checkout-msg").textContent = "";
  try {
    const list = await api("/addresses");
    const sel = $("addr-list");
    sel.innerHTML = "";
    list.forEach((a) => {
      const o = document.createElement("option");
      o.value = a.id;
      o.textContent = `${a.receiver} ${a.phone} · ${a.province}${a.city}${a.district}${a.detail}`;
      sel.appendChild(o);
    });
    if (!list.length) {
      const o = document.createElement("option");
      o.value = "";
      o.textContent = "还没有收货地址，点下面按钮添加一个示例地址";
      sel.appendChild(o);
    }
    openModal("checkout-modal");
    $("checkout-total").textContent = state.cart.amount;
  } catch (e) { toast(e.message, true); }
}

async function addSampleAddress() {
  try {
    await api("/addresses", { method: "POST", body: {
      receiver: "演示用户", phone: "13800000000", province: "广东省", city: "深圳市",
      district: "南山区", detail: "科技园 1 号 A 座 101", is_default: true } });
    toast("示例地址已添加");
    openCheckout();
  } catch (e) { toast(e.message, true); }
}

async function placeOrder() {
  const addressId = Number($("addr-list").value);
  if (!addressId) { $("checkout-msg").textContent = "请先添加收货地址"; return; }
  $("btn-place-order").disabled = true;
  try {
    // 幂等键：双击/网络重试时不会产生两张订单（后端按 key 去重）
    const key = "ui-" + Date.now() + "-" + Math.random().toString(16).slice(2, 8);
    const order = await api("/orders", { method: "POST",
      body: { address_id: addressId, remark: $("remark").value || "" },
      extraHeaders: { "Idempotency-Key": key } });
    closeModal("checkout-modal");
    toast("下单成功 " + order.order_no + "，应付 " + order.amount);
    await refreshCart();
    await openOrders();
  } catch (e) {
    $("checkout-msg").textContent = e.message;
  } finally { $("btn-place-order").disabled = false; }
}

/* ---------------- 订单 ---------------- */
const STATUS_TEXT = { CREATED: "待支付", PAID: "已支付", SHIPPED: "已发货",
                      COMPLETED: "已完成", CANCELLED: "已取消" };

async function openOrders() {
  if (!state.user) { openModal("auth-modal"); return; }
  openModal("orders-modal");
  const box = $("order-list");
  box.innerHTML = '<div class="empty">加载中…</div>';
  try {
    const data = await api("/orders?page=1&size=20");
    box.innerHTML = "";
    if (!data.items.length) { box.innerHTML = '<div class="empty">还没有订单</div>'; return; }
    data.items.forEach((o) => {
      const row = document.createElement("div");
      row.className = "row";
      const goods = o.items.map((i) => `${i.title}×${i.qty}`).join("，");
      row.innerHTML = `
        <div class="grow">
          <div>${o.order_no} <span class="meta">${STATUS_TEXT[o.status] || o.status}</span></div>
          <div class="meta">${goods}</div>
          <div class="meta">${o.address}</div>
        </div>
        <div class="price">¥${o.amount}</div>`;
      if (o.status === "CREATED") {
        const pay = document.createElement("button");
        pay.className = "btn primary"; pay.type = "button";
        pay.innerHTML = icon("card", 16) + " 支付";
        pay.onclick = () => orderAction(o.order_no, "pay");
        row.appendChild(pay);
      }
      if (o.status === "CREATED" || o.status === "PAID") {
        const cancel = document.createElement("button");
        cancel.className = "btn danger"; cancel.type = "button";
        cancel.innerHTML = icon("x", 16) + " 取消";
        cancel.onclick = () => orderAction(o.order_no, "cancel");
        row.appendChild(cancel);
      }
      box.appendChild(row);
    });
  } catch (e) { box.innerHTML = `<div class="empty">${e.message}</div>`; }
}

async function orderAction(orderNo, act) {
  try {
    await api(`/orders/${orderNo}/${act}`, { method: "POST" });
    toast(act === "pay" ? "支付成功" : "订单已取消");
    await openOrders();
    await loadProducts();
  } catch (e) { toast(e.message, true); }
}

/* ---------------- 登录 / 注册 ---------------- */
let authMode = "login";

function setAuthMode(mode) {
  authMode = mode;
  $("tab-login").classList.toggle("on", mode === "login");
  $("tab-reg").classList.toggle("on", mode === "reg");
  $("f-email").hidden = mode !== "reg";
  $("f-email-wrap").hidden = mode !== "reg";
  $("auth-submit").textContent = mode === "login" ? "登 录" : "注 册";
  $("auth-msg").textContent = "";
}

async function submitAuth() {
  const username = $("f-user").value.trim();
  const password = $("f-pass").value;
  const email = $("f-email").value.trim();
  $("auth-msg").textContent = "";
  try {
    if (authMode === "reg") {
      if (username.length < 3) throw new Error("用户名至少 3 位");
      if (password.length < 6) throw new Error("密码至少 6 位");
      if (!email.includes("@")) throw new Error("邮箱格式不对");
      await api("/auth/register", { method: "POST", auth: false,
        body: { username, password, email } });
      toast("注册成功，正在登录");
    }
    const data = await api("/auth/login", { method: "POST", auth: false,
      body: { username, password } });
    state.token = data.token; state.user = data.user;
    localStorage.setItem("shop_token", data.token);
    renderAuth();
    closeModal("auth-modal");
    toast("登录成功");
    await refreshCart();
  } catch (e) { $("auth-msg").textContent = e.message; }
}

/* ---------------- 事件绑定 ---------------- */
function bind() {
  $("search-btn").onclick = () => { state.q = $("q").value.trim(); state.page = 1; loadProducts(); };
  $("q").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); state.q = $("q").value.trim(); state.page = 1; loadProducts(); }
  });
  $("prev-page").onclick = () => { if (state.page > 1) { state.page--; loadProducts(); } };
  $("next-page").onclick = () => { state.page++; loadProducts(); };
  $("btn-add-cart").onclick = addToCart;
  $("cart-btn").onclick = async () => { await refreshCart(); openModal("cart-modal"); };
  $("btn-checkout").onclick = openCheckout;
  $("add-address-btn").onclick = addSampleAddress;
  $("btn-place-order").onclick = placeOrder;
  $("orders-btn").onclick = openOrders;
  $("auth-btn").onclick = () => { setAuthMode("login"); openModal("auth-modal"); };
  $("logout-btn").onclick = logout;
  $("tab-login").onclick = () => setAuthMode("login");
  $("tab-reg").onclick = () => setAuthMode("reg");
  $("auth-submit").onclick = submitAuth;
  // 结算里没地址时的兜底入口（录屏里也用它）
  const sel = $("addr-list");
  sel.addEventListener("change", () => {
    if (!sel.value) { $("checkout-msg").textContent = "点这里添加示例地址："; }
  });
}

async function main() {
  paintIcons();
  bind();
  await bootUser();
  await loadCategories();
  await loadProducts();
  await refreshCart();
}

main();
