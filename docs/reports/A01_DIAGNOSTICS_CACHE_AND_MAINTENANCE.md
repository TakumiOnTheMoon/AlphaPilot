# A01 交付报告 — 诊断接口防抖缓存 & 过期记录低频自动清理

> 规范：`AGENTS.md` §6.1；Commit `refactor(A01): add TTL cache for diagnostics counts and throttled cleanup runner`。
> 基线：`1875a24`（F01）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 诊断表行数短缓存（30s TTL）
- `backend/app/services/diagnostics.py`：
  - `DEFAULT_COUNTS_TTL_SECONDS = 30.0`；`get_cached_table_counts(db, tables, ttl_seconds=30, force_refresh=False)`：进程内线程安全 TTL 缓存，仅对白名单表做 `COUNT(*)`；
  - `reset_table_counts_cache()` 测试/重置钩子；实际清理成功后自动失效缓存。
- `backend/app/api/system_diagnostics.py::diagnostics_summary`：使用缓存计数并新增 `force_refresh` 查询参数（`true` 时绕过缓存）。

### 2. 低频自动清理钩子
- `backend/app/services/diagnostics.py::run_lightweight_maintenance(db, retention_days=30, dry_run=False, force=False, throttle_seconds=3600)`：
  - 复用 `cleanup_expired_alert_cooldowns` / `cleanup_old_runtime_events` 语义（过期 `alert_cooldowns` + 超 `retention_days` 的 `system_runtime_events`）；
  - PostgreSQL advisory lock（`MAINTENANCE_LOCK_KEY = 728391045922`）防并发重入 + 进程内 1 小时节流时间戳（默认），返回 `status: success|skipped|dry_run` 与 `reason`；
  - `dry_run=True` 仅 `SELECT COUNT(*)` 预览待清理行数，零删除。
- `POST /api/v1/system/diagnostics/cleanup`：复用 `run_lightweight_maintenance`，新增 `dry_run` 与 `force` 参数，`CleanupResponse` 增 `status`/`reason` 字段。

### 3. 测试与验证
- 新增业务域测试 `backend/tests/test_diagnostics.py`：TTL 缓存命中/过期/强制刷新、`dry_run` 零删除、节流跳过、advisory lock 持锁跳过。
- 局部门禁（全新 PG17 临时 schema `a01_s1`）：ruff/format/mypy 通过；5 项诊断测试通过。

## 影响与边界
- 缓存为进程内实现（单实例有效，多实例各自缓存 30s）；`force_refresh=true` 可即时读取真实行数。
- 默认基线不变；`dry_run` 与节流不触碰账本；无新迁移、无重依赖。
