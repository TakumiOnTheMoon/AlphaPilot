# A05 交付报告 — `liveness` / `readiness` 健康探针规范化 & 统一 `error_code`

> 规范：`AGENTS.md` §6.1；Commit `refactor(A05): add live/ready health probes and standardize error_code payloads`。
> 基线：`0214b8e`（F05）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 分离存活与就绪探针（`backend/app/api/routes.py`）
- 保留 `/health` 与 `/ready` 向后兼容。
- 新增 `GET /health/live`：纯进程级存活探针，不查数据库，恒快返回 `{"status": "ok"}`。
- 新增 `GET /health/ready`：轻量 `SELECT 1` + `alembic_version` revision 检查，正常 `200 {"status":"ok","code":"READY","alembic_revision":...}`；异常 `503 {"status":"degraded","code":"DB_UNAVAILABLE","detail":"database unavailable"}`，不泄露 DSN 或堆栈。

### 2. 统一结构化错误响应
- `services/rate_limit.py`：429 响应统一包含 `code: "RATE_LIMITED"`、`detail` 与 `error` 字段，保持 `Retry-After` 响应头；`main.py` 中间件原样透出。

### 3. 测试与验证
- `backend/tests/test_health_probes.py`：`/health/live` 不触 DB、旧端点兼容、`/health/ready` 正常 200 与模拟 DB 异常 503（断言不含 DSN/Traceback）；`test_rate_limit_config.py` 断言 `429` 含 `code: "RATE_LIMITED"`。
- 局部门禁（全新 PG17 临时 schema）：ruff/format/mypy 通过；3 项相关测试通过。

## 影响与边界
- 默认基线不变；未触碰 `ledger_transactions`；探针为只读检查。
