# A02 交付报告 — 任务运行历史检索 API & 诊断分页优化

> 规范：`AGENTS.md` §6.1；Commit `refactor(A02): add paginated diagnostics jobs/events APIs and payload bounds`。
> 基线：`0d7ce1f`（F02）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 统一分页检索接口（`backend/app/api/system_diagnostics.py`）
- `GET /api/v1/system/diagnostics/jobs`（`require_auth`）：按 `job_name`、`status`（`succeeded`/`success`/`failed`/`running`/`skipped`/`partial`）、`limit`（默认 30，上限 100）、`offset` 分页查询 `sync_job_runs`；显式限定返回字段；限定 90 天最大时间跨度防无界全表扫描。
- `GET /api/v1/system/diagnostics/events`（`require_auth`）：按 `severity`、`source`、`event_type`、`limit`/`offset` 分页查询 `system_runtime_events`，返回 `next_offset`；显式限定字段并限制 90 天时间跨度，避免一次性拉取过多 JSONB payload。

### 2. 安全边界与性能加固（`backend/app/services/diagnostics.py`）
- `MAX_EVENT_MESSAGE_CHARS = 1000`：单条 `message` 安全截断。
- `MAX_EVENT_PAYLOAD_BYTES = 8192`：`_bounded_payload` 对超大 JSONB payload 截断为 `{"truncated": true, "preview": ...}`，对不可序列化对象降级，防止异常堆栈撑爆行体积。

### 3. 测试与验证
- `backend/tests/test_diagnostics_pagination.py`：分页/过滤/去重准确性、`next_offset`、`require_auth` 401、超大 `message` 与 `payload` 安全截断。
- 局部门禁（全新 PG17 临时 schema）：ruff/format/mypy 通过；4 项诊断测试通过。

## 影响与边界
- 默认基线不变；未触碰 `ledger_transactions`；无新迁移与重依赖。
- 查询时间窗固定 90 天；更早的历史记录可通过清理策略归档/删除。
