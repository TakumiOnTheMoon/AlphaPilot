# F24 交付报告 — 规则试运行预览 API & 可选同步收尾钩子

> 规范：`AGENTS.md` §6.1；Commit `feat(F24): add alert rules dry-run API and optional auto-sync hook`。
> 基线：`5e6d578`（A16）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- `backend/app/api/alert_rules.py`：
  - `POST /api/v1/alerts/sentinel/evaluate`（`require_auth`）：零副作用 Dry-Run，返回 `triggers[]`、`evaluated_count`、`markdown_summary`、`cooldown_status`。**路径说明**：仓库既有 Phase E `POST /api/v1/alerts/evaluate`（写 `alert_events` 与 `job_runs`），为避免破坏既有测试与语义冲突，哨兵只读评估挂在 `/alerts/sentinel/evaluate`。
  - `run_post_sync_sentinel_hook(session)`：仅在 `AUTO_SYNC_ENABLED=true` 且 `ALERT_RULES_AUTO_DISPATCH_ENABLED=true` 时运行，复用 `alert_cooldowns` 同 key 去重并经 `A15::dispatch_notification` 分发；异常仅记日志类型名，绝不阻塞主同步。
- 新增 `ALERT_RULES_AUTO_DISPATCH_ENABLED=false`（`core/config.py`、`.env.example`、`/system/diagnostics/config` 白名单）；接入 `no-store` 与 auth coverage；更新 `test_rate_limit_config.py` 白名单断言。
- 单测 `backend/tests/test_alert_rules_api.py`：Dry-Run 零副作用、默认关闭、开启后同 key 冷却去重与 mock 分发、缓存头。
