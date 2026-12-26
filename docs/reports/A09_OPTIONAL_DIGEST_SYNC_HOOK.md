# A09 交付报告 — 可选定时巡检 Telegram 推送钩子

> 规范：`AGENTS.md` §6.1；Commit `refactor(A09): add optional daily watchlist digest Telegram sync hook`。
> 基线：`67dcc97`（F13）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 配置与白名单
- 新增 `WATCHLIST_DIGEST_TELEGRAM_ENABLED=false`（默认关闭，不破坏既有 8 项基线），同步写入 `.env.example`、`/system/diagnostics/config` 白名单（`SafeRuntimeConfigOut`）与前端 `RuntimeConfigCard`「摘要推送」徽章。

### 2. 同步收尾钩子 `services/digest_sync_hook.py`
- 仅在 `AUTO_SYNC_ENABLED=true` 且 `WATCHLIST_DIGEST_TELEGRAM_ENABLED=true` 且 `NOTIFY_TELEGRAM_ENABLED=true` 时触发；接入 `auto_sync.py::_default_steps` 的质量巡检钩子旁。
- 复用 `F13::build_watchlist_digest_preview_data` 生成只读摘要，经 `notifications.send_telegram_text` 发送；使用既有 `get_alert_cooldown_store()` + 自然日 key（`watchlist-digest:YYYY-MM-DD`）确保同日最多推送 1 次；任何失败仅记日志并吞掉，绝不阻塞主同步流程。

### 3. 测试与验证
- `backend/tests/test_digest_sync_hook.py`：默认关闭不触发、三开关全开触发且同日去重/次日可再发、配置白名单字段断言。
