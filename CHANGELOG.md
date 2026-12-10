# Changelog

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)；日期为本地时间。

## [0.1.0] - 2026-12-11

### 新增
- 分层架构骨架：`api/v1 → services → repositories → models`，配置/日志/错误信封/鉴权依赖落在 `core/`。
- 认证：注册、登录（JWT + jti 撤销）、登出、当前用户；密码 PBKDF2-SHA256 加盐存储。
- 商品：分类、列表（关键词/分类/分页/排序）、详情、SKU 列表；`%` 通配符转义。
- 购物车：游客/登录/失效令牌三态语义；加购、改量、移除。
- 地址：增删改查 + 默认地址互斥。
- 订单：购物车结算（默认地址兜底、`Idempotency-Key` 幂等）、列表、详情、支付、取消、发货、确认收货。
- 业务规则：SKU 级库存条件扣减、整数分金额、订单状态机、分页硬上限 1-50。
- 统一响应信封 `{code,message,data,trace_id}` + `X-Trace-Id` + 访问日志。
- 原生店面：商品网格/搜索/分类/详情选 SKU/购物车/结算/订单支付；图标集中在 `static/icons.js`。
- 工程化：`tests/`（pytest 28 条）、`scripts/selftest.py`（59 项端到端）、`scripts/ui_check.py`（店面冒烟）。
- 交付物：Dockerfile、docker-compose.yml、README、接口文档、LICENSE(MIT)、启动脚本。

### 说明
- 开发机无 Docker，镜像未实机构建；Dockerfile 按官方 slim 镜像 + 非 root 编写。
- 干净 venv（仅 `pip install -r requirements.txt`）冷启动空库，`selftest` 59/59 通过。
- 数据库为单文件 SQLite，schema 升级由 `app/db/init_db.py` 的补列守卫兜底。
