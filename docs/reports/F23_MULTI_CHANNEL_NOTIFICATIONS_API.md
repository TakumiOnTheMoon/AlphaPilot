# F23 交付报告 — 推送渠道状态、测试发送与一键分发 API

> 规范：`AGENTS.md` §6.1；Commit `feat(F23): add notification channels status, test and dispatch APIs`。
> 基线：`d8bab0a`（A15）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- 新增 `backend/app/api/notifications.py` 并注册路由：
  - `GET /api/v1/notifications/channels`（`require_auth`）：返回 7 渠道 `{channel, enabled, configured}`，绝不回传 URL/Token/Secret。
  - `POST /api/v1/notifications/test`（`require_auth`）：向已启用且配置完成的渠道发送无害测试消息，未配置返回 400 `no_configured_channels`。
  - `POST /api/v1/notifications/dispatch`（`require_auth`）：一键广播「每日巡检摘要（F13）」「组合调仓计划（F19）」或自定义研究摘要，正文 3500 字符上限保护。
- 同步更新 `/system/diagnostics/config` 白名单（6 个新渠道开关）、`cache_headers.py` `no-store` 名单与 auth coverage。
- 可选同步钩子升级 `services/digest_sync_hook.py`：在 `AUTO_SYNC_ENABLED=true` + `WATCHLIST_DIGEST_TELEGRAM_ENABLED=true` 时向所有已启用且配置完成的渠道分发，保留 `alert_cooldowns` 同日去重与既有 A09 测试契约。
- 单测 `backend/tests/test_notifications_api.py` 100% mock HTTP，验证脱敏状态、测试发送、自定义分发与 400 分支。
