# API 规格（API Specification）

> 规范优先级：AGENTS.md > README.md > docs/。本文为 **REST 草案**，Phase 1+ 随实现定稿。
> 所有接口统一前缀 `/api/v1`；错误统一错误码与结构化响应。

## 1. 约定

- 认证：会话/令牌；敏感操作需二次确认。
- 响应统一信封：`{ "data": ..., "meta": {...} }`；错误 `{ "error": { "code", "message" } }`。
- 时间：ISO 8601（UTC 存储，按用户时区展示）。
- 数据响应附 `source`、`captured_at`、`is_delayed`、`quality_status`（适用时）。

## 2. 主要资源（草案）

### 认证
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET  /api/v1/auth/me`

### 市场与行情
- `GET /api/v1/market/overview`（指数、涨跌家数、热度、更新时间与延迟状态）
- `GET /api/v1/securities/search?q=`（代码/名称/拼音）
- `GET /api/v1/securities/{code}`（基础信息）
- `GET /api/v1/securities/{code}/quote`
- `GET /api/v1/securities/{code}/bars?period=daily&from=&to=`
- `GET /api/v1/securities/{code}/financials`
- `GET /api/v1/securities/{code}/announcements`
- `GET /api/v1/securities/{code}/news`

### 自选股
- `GET/POST /api/v1/watchlists`
- `POST/DELETE /api/v1/watchlists/{id}/items`
- `POST /api/v1/watchlists/import`、`GET /api/v1/watchlists/export`

### 观察规则
- `GET/POST /api/v1/alert-rules`
- `GET/PUT/DELETE /api/v1/alert-rules/{id}`
- `POST /api/v1/alert-rules/{id}/enable|disable`
- `POST /api/v1/alert-rules/{id}/simulate`（历史模拟，明确标注）
- `GET /api/v1/alert-rules/{id}/runs`

### 通知
- `GET /api/v1/notifications`
- `POST /api/v1/notifications/test`

### AI
- `GET/PUT /api/v1/ai/config`
- `POST /api/v1/ai/test-connection`
- `POST /api/v1/ai/analyze`（task_type + input；返回结构化输出 + 输入摘要 + 来源）

### 持仓与交易
- `GET/POST /api/v1/portfolios`
- `GET/POST /api/v1/portfolios/{id}/transactions`
- `GET /api/v1/portfolios/{id}/positions`
- `GET /api/v1/portfolios/{id}/performance`

### 系统设置
- `GET/PUT /api/v1/settings/data-source`
- `GET/PUT /api/v1/settings/notifications`
- `GET /api/v1/system/status`、`GET /api/v1/system/jobs`
- `GET /api/v1/system/export`、`POST /api/v1/system/import`

> **禁止**任何交易/下单/撤单相关接口（R1）。
