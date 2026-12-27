# A15 交付报告 — 统一多渠道推送适配器

> 规范：`AGENTS.md` §6.1；Commit `refactor(A15): add unified multi-channel notification adapters`。
> 基线：`49f7c5f`（U14）；纯标准库 `urllib` / `hmac`，零第三方 IM SDK，全部渠道默认关闭。

## 完成内容

### 1. 包结构兼容
- 将原 `services/notifications.py` 无损迁移为 `services/notifications/__init__.py`，保留全部既有导出与测试；新增 `services/notifications/channels.py`。

### 2. 统一模型与 7 大渠道
- `NotificationChannel`（`telegram`/`feishu`/`dingtalk`/`wecom`/`discord`/`slack`/`webhook`）、`NotificationMessage`、`DeliveryResult`。
- Telegram 复用既有 `NOTIFY_TELEGRAM_ENABLED` 与 `send_telegram_text`；飞书（HMAC-SHA256 签名 + interactive card）、钉钉（timestamp+HMAC 加签 + markdown）、企业微信（markdown）、Discord（embeds/content 截断）、Slack（mrkdwn blocks）、通用 Webhook（JSON + 可选 HMAC 头）全部通过标准库实现。
- `channel_status()` 仅返回 `{channel, enabled, configured}`，绝不返回 URL/Token/Secret；`dispatch_notification()` 逐渠道隔离异常/超时，日志仅记渠道名与异常类型。

### 3. 配置与测试
- `core/config.py` 与 `.env.example` 新增 6 大渠道开关与占位配置（全部默认 `false`）。
- `backend/tests/test_notification_channels.py`：100% mock HTTP，覆盖 7 渠道 payload、飞书/钉钉加签算法、失败隔离、零密钥泄露。
