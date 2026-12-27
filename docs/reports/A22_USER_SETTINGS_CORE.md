# A22 交付报告 — 多用户加密配置中心 Schema、加密引擎与服务层

> 规范：`AGENTS.md` §6.1；Commit `refactor(A22): add encrypted multi-user settings schema and service`。
> 唯一授权迁移：`0023_user_settings_center`（从 `0022_request_metrics_and_alerts` 线性升级）。

## 完成内容

- **迁移与模型**：`alembic/versions/0023_user_settings_center.py` 创建 `user_notification_channels`、`user_api_credentials`、`user_preferences`（均带 `user_id` 外键、唯一约束与索引），`app/db/models.py` 新增对应 ORM 模型；未触碰 `ledger_transactions` 与 `screener_presets`。
- **加密引擎** `core/secret_crypto.py`：标准库 HMAC-SHA256 认证流加密（随机 16 字节 nonce + `v1:` 前缀 + encrypt-then-MAC），`SETTINGS_ENCRYPTION_KEY` 默认空；未配置时写操作抛 `EncryptionNotConfigured`，错误密钥/篡改抛 `DecryptionError`；`mask_secret` 仅输出 `****a3f9` 掩码。
- **服务层** `services/user_settings_service.py`：按 `user_id` 严格隔离的渠道/API 凭证/偏好 CRUD、留空保旧密钥、5 类偏好强类型范围校验、脱敏 DTO、健康摘要与非敏感偏好导出。
- **按用户分发**：新增 `domain/notifier.py`（`dispatch_user_notifications` 仅使用用户级已解密配置，不借用全局 `.env` 密钥；`channel_configs=None` 时保持既有单机模式兼容）；扩展 `domain/alert_rules_engine.py` 的 `build_alert_rule_config` 与 `enabled_rules` 过滤。
- 单测：`tests/test_user_settings_crypto.py`、`tests/test_user_settings_service.py`。
