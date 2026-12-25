# A04 交付报告 — 重接口进程内限流保护 & 脱敏运行时配置自检

> 规范：`AGENTS.md` §6.1；Commit `refactor(A04): add optional in-memory rate limiter and redacted diagnostics config API`。
> 基线：`44d8285`（F04）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 轻量进程内限流器
- 新增 `backend/app/services/rate_limit.py`：滑动窗口（按 `client_key + endpoint` 隔离，线程安全），默认宽松阈值（`stress-test/batch`、`snapshots/batch`、`data-quality/audit` 各 10 次 / 60s，其余默认 30 次 / 60s）。
- 超限时返回标准 `429 Too Many Requests` + `Retry-After` 响应头与 `code=rate_limited`；`RATE_LIMIT_ENABLED=false` 默认关闭零开销；`reset_rate_limit()` 测试重置钩子。
- `main.py` 中间件在重接口前置调用 `check_rate_limit`，保护批量与 CSV 导出端点。
- `config.py` / `.env.example` 增 `rate_limit_enabled: bool = False` / `RATE_LIMIT_ENABLED=false`。

### 2. 脱敏运行时配置自检
- `backend/app/api/system_diagnostics.py`：新增 `GET /api/v1/system/diagnostics/config`（`require_auth`），**严格白名单**返回 `app_version`、`auth_required`、`auto_sync_enabled`、`auto_sync_quality_audit_enabled`、`realtime_quotes_mode`、`alert_cooldown_backend`、`request_log_slow_ms`、`rate_limit_enabled`。
- 不输出任何密码、API Key、Token、DSN 或环境变量原文；Pydantic `response_model` 仅序列化白名单字段。

### 3. 测试与验证
- `backend/tests/test_rate_limit_config.py`：放行/超限 429/`Retry-After`/端点隔离/窗口过期恢复；配置接口严格白名单（断言不含 `secret`/`token`/`password`/`dsn`/`postgresql`/`api_key` 等敏感键名与值）与 `require_auth` 401。
- 局部门禁（全新 PG17 临时 schema）：ruff/format/mypy 通过；2 项 A04 测试通过。

## 影响与边界
- 默认关闭限流，测试无干扰；进程内实现仅适用于单实例误操作保护；未触碰 `ledger_transactions`。
