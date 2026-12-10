# 星辰商城 · 企业版

一个**分层架构、可部署、可测试**的电商后端 + 原生店面，作为 CasePilot 的企业级被测靶场。
业务闭环完整：注册登录 → 商品/分类/SKU → 购物车 → 地址 → 下单 → 支付 → 发货 → 完成 / 取消，
并把电商最容易出事故的规则（金额、库存、幂等、状态机、鉴权语义）显式实现并写进接口文档。

- 技术栈：FastAPI 0.115 · SQLAlchemy 2.0 · Pydantic v2 · SQLite · loguru · PyJWT
- 端口：`8700`（本地）
- 接口：**25 个操作 / 21 条路径**，Swagger 在 `/docs`
- 测试：`pytest` 28 条契约测试 + `scripts/selftest.py` 59 项端到端自测 + `scripts/ui_check.py` 店面冒烟

---

## 1. 架构

```
                       ┌──────────────────────────────┐
  浏览器 / 测试工具 ──▶ │  FastAPI app (app/main.py)    │
                       │  中间件：trace_id / 访问日志 / 耗时 │
                       └──────────────┬───────────────┘
                                      │
                       ┌──────────────▼───────────────┐
                       │  api/v1  路由层（只做校验+转发）  │
                       │  auth catalog cart addresses orders health │
                       └──────────────┬───────────────┘
                                      │
                       ┌──────────────▼───────────────┐
                       │  services  业务规则层           │
                       │  auth / catalog / cart / order / address │
                       └──────────────┬───────────────┘
                                      │
                       ┌──────────────▼───────────────┐
                       │  repositories  数据访问层       │
                       │  user / product / cart / order │
                       └──────────────┬───────────────┘
                                      │
                       ┌──────────────▼───────────────┐
                       │  models  SQLAlchemy 2.0       │
                       │  users/tokens/addresses/categories │
                       │  products/skus/carts/orders/order_items │
                       └──────────────┬───────────────┘
                                      │
                                  SQLite（data/shop.db）
```

分层约定（评审可以直接按这条查）：

| 层 | 允许做什么 | 不允许做什么 |
|---|---|---|
| `api/v1` | 参数校验（Pydantic/Query）、取当前用户、调服务、包信封 | 写业务规则、拼 SQL |
| `services` | 业务规则、事务边界、状态机、金额计算 | 直接接收 Request、拼 HTML |
| `repositories` | SQL/ORM 查询、条件更新库存 | 抛 HTTP 语义异常（只做数据） |
| `models` | 表结构、关系、状态常量 | 业务分支 |

横向能力：`core/` 放配置、日志、错误信封、鉴权依赖、密码与 JWT；`schemas/` 放入出参模型。

---

## 2. 快速开始（裸机）

```bash
# 1) 依赖（Python 3.12）
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

# 2) 配置（可选；不配走 dev 默认值）
copy .env.example .env

# 3) 启动
uvicorn app.main:app --host 127.0.0.1 --port 8700
```

打开 <http://127.0.0.1:8700> 是店面，<http://127.0.0.1:8700/docs> 是 Swagger。
Windows 也可以双击 `启动星辰商城-企业版.bat`（会优先用 `%PYTHON%`，其次 `.venv`，最后 PATH 里的 `python`）。

演示账号（seed 自动创建）：

| 账号 | 密码 | 说明 |
|---|---|---|
| `demo` | `demo123` | 预置 1 个默认地址，可直接下单 |
| `tester` | `test123` | 无地址，用来验「缺地址 422」 |

自测：

```bash
pytest tests -q                 # 契约测试（临时库，不碰开发库）
python scripts/selftest.py      # 端到端 59 项（需要服务已启动）
python scripts/ui_check.py      # 真浏览器走一遍店面（截图落 logs/ui/）
```

---

## 3. 部署（Docker）

```bash
docker build -t star-mall:0.1.0 .
docker run -d --name star-mall -p 8700:8700 \
  -e SHOP_ENV=prod -e SHOP_SECRET_KEY=<换成随机长串> \
  -v %cd%/data:/app/data star-mall:0.1.0
# 或
docker compose up -d --build
```

- 生产必须设 `SHOP_ENV=prod` + `SHOP_SECRET_KEY`，缺失会**拒绝启动**（不会拿开发密钥上线）。
- SQLite 文件挂在 `data/`，容器重建不丢数据；换 MySQL 时改 `SHOP_DATABASE_URL` 并补驱动。
- 健康检查：容器内 `GET /healthz`（裸 JSON，不进信封，给编排用）。

> 说明：本项目提交时**未在本机实机构建镜像**（开发机无 Docker），Dockerfile 按官方 slim 镜像编写并做了非 root 运行；首次构建请以 `docker build` 输出为准。
>
> 已实机验证的部分：新建干净 venv → `pip install -r requirements.txt` → 用空库冷启动 → 对 8701 实例跑 `scripts/selftest.py`，**59/59 通过**（种子自动灌入）。

---

## 4. 接口一览（25 个操作）

| 组 | 方法与路径 | 说明 |
|---|---|---|
| 健康 | `GET /api/v1/health` | 探活 + 运行时长 |
| 健康 | `GET /api/v1/meta` | 版本/环境/依赖版本/数据规模 |
| 认证 | `POST /api/v1/auth/register` | 注册（用户名/邮箱唯一，重复 409） |
| 认证 | `POST /api/v1/auth/login` | 登录，返回 JWT；错密码 401 |
| 认证 | `POST /api/v1/auth/logout` | 登出，令牌立即失效（jti 撤销） |
| 认证 | `GET /api/v1/auth/me` | 当前用户 |
| 商品 | `GET /api/v1/categories` | 分类列表 |
| 商品 | `GET /api/v1/products` | 搜索 `q` / 分类 `category_id` / 分页 `page,size` / 排序 `sort` |
| 商品 | `GET /api/v1/products/{id}` | 详情（含 SKU 与库存） |
| 商品 | `GET /api/v1/products/{id}/skus` | SKU 列表 |
| 购物车 | `GET /api/v1/cart` | 游客 200 空车；无效 token 401 |
| 购物车 | `POST /api/v1/cart/items` | 加购（同 SKU 累加，qty 1-99） |
| 购物车 | `PATCH /api/v1/cart/items/{id}` | 改数量（1-99） |
| 购物车 | `DELETE /api/v1/cart/items/{id}` | 移除条目 |
| 地址 | `GET /api/v1/addresses` | 我的地址 |
| 地址 | `POST /api/v1/addresses` | 新增（可设默认） |
| 地址 | `PUT /api/v1/addresses/{id}` | 修改 |
| 地址 | `DELETE /api/v1/addresses/{id}` | 删除 |
| 订单 | `POST /api/v1/orders` | 购物车结算；`Idempotency-Key` 幂等；不传地址走默认 |
| 订单 | `GET /api/v1/orders` | 我的订单（状态筛选/分页） |
| 订单 | `GET /api/v1/orders/{order_no}` | 详情（只能看自己的） |
| 订单 | `POST /api/v1/orders/{order_no}/pay` | 支付（CREATED → PAID） |
| 订单 | `POST /api/v1/orders/{order_no}/cancel` | 取消（回补库存） |
| 订单 | `POST /api/v1/orders/{order_no}/ship` | 发货（PAID → SHIPPED） |
| 订单 | `POST /api/v1/orders/{order_no}/complete` | 确认收货（SHIPPED → COMPLETED） |

统一响应信封：

```json
{"code": 0, "message": "ok", "data": {}, "trace_id": "6f1c2a9b3d4e"}
```

失败时 `code` 为业务错误码（如 `STOCK_NOT_ENOUGH`），HTTP 状态码同步；响应头带 `X-Trace-Id`，日志按同一 `trace_id` 可串起来。
字段级明细见 [`docs/接口文档.md`](docs/接口文档.md)。

---

## 5. 业务规则（刻意埋的「深水区」，测试可以直接照着写断言）

1. **库存挂在 SKU 上**：下单逐条条件扣减（`stock >= qty` 才更新）；任一条不足 → 整单回滚、409、**不产生订单**；取消订单回补库存。
2. **金额只算整数分**：`amount_cent = Σ price_cent × qty`；对外同时给 `amount_cent`（int）与 `amount`（`"798.00"` 字符串），前端不做金额加减。
3. **下单幂等**：同用户 + 同 `Idempotency-Key` 重复提交 → 返回同一 `order_no`（200，非 201），库存只扣一次。
4. **订单状态机**：`CREATED → PAID → SHIPPED → COMPLETED`；`CREATED/PAID → CANCELLED`；其他迁移一律 409。
5. **鉴权三态**（最容易踩）：`GET /cart` 不带 token = 游客 200 空车；带了无效/已登出 token = 401；订单接口无 token = 401。
6. **分页硬上限**：`size` 1-50（51 → 422），`page` 从 1 起（0 → 422）。
7. **下单地址**：不传 `address_id` 用默认地址；没有默认地址 → 422「请先添加收货地址」。
8. **登录失败文案固定**：「用户名或密码错误」（401），不区分账号不存在与密码错，防枚举。

---

## 6. 种子数据（价格表锁死，测试/演示依赖）

| 分类 | SPU | 价格（分） | SKU 数 | 备注 |
|---|---|---|---|---|
| 数码 | 机械键盘 K87 | 39900（¥399.00） | 2（黑轴/红轴） | 金额核对基准：2 件 = 79800 分 |
| 数码 | 4K 显示器 | 189900 起 | 2 | **库存 0**，超卖测试用 |
| 数码 | 无线鼠标 M3 | 9900 | 1 | |
| 家居 | 人体工学椅 | 129900 / 149900 | 2 | |
| 家居 | 桌面台灯 | 12900 | 1 | |
| 家居 | 保温杯 500ml | 6900 | 2 | |
| 箱包食品 | 帆布双肩包 | 15900 | 1 | **库存 3**，超卖测试用 |
| 箱包食品 | 拿铁咖啡券 10 张 | 8800 | 1 | |

共 3 分类 / 8 SPU / 12 SKU；`demo` 预置默认地址（广东省深圳市南山区）。

---

## 7. 目录

```
enterprise-shop/
├── app/
│   ├── main.py                create_app：中间件/异常/路由/静态页
│   ├── core/                  config logging errors security deps trace
│   ├── api/v1/                auth catalog cart addresses orders health
│   ├── schemas/               common（信封） shop（出入参）
│   ├── models/                user product cart order
│   ├── repositories/          user product cart order
│   ├── services/              auth catalog cart order address
│   └── db/                    session init_db（建表 + 幂等 seed + 补列守卫）
├── static/                    index.html app.js styles.css icons.js favicon.svg
├── tests/                     conftest + test_auth/catalog/cart/orders
├── scripts/                   selftest.py（端到端） ui_check.py（店面冒烟）
├── docs/接口文档.md            投喂/联调用的完整接口与规则说明
├── Dockerfile  docker-compose.yml  requirements*.txt  .env.example
├── 启动星辰商城-企业版.bat
└── LICENSE  CHANGELOG.md
```

---

## 8. 已知边界

- 单库 SQLite + 进程内事务，适合单机演示；并发压测请换 MySQL/PostgreSQL。
- 支付是**模拟支付**（直接改状态），不对接真实支付网关。
- 没有后台管理端：发货/完成接口按「订单归属用户」鉴权，便于测试跑状态机。
- schema 升级用 `app/db/init_db.py` 的补列守卫；多环境版本化迁移建议后续引入 alembic。

## 9. License

MIT，见 [LICENSE](LICENSE)。
