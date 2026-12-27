# F30 交付报告 — 全量多用户配置中心 API

> 规范：`AGENTS.md` §6.1；Commit `feat(F30): add multi-user settings, API keys and preferences APIs`。
> 基线：`06e1e20`（A22）；迁移 head `0023_user_settings_center`。

## 完成内容

- 新增 `backend/app/api/user_settings.py` 并注册路由（全部 `require_auth` + `no-store`，严格按 `current_user.id` 隔离，未登录或匿名本地模式访问个人配置返回 401；不借用管理员全局 `.env` 密钥）：
  - 推送渠道：`GET/PUT/DELETE /settings/channels[/{channel_type}]`、`POST /settings/channels/{channel_type}/test`（用户级隔离分发 + 测试时间/结果落库）。
  - 外部 API 凭证：`GET/PUT/DELETE /settings/api-keys[/{service_key}]`、`POST .../test`（默认仅校验配置，不发起外网请求；可注入 transport 做连通性测试）。
  - 偏好与规则：`GET /settings/preferences`、`PUT /settings/preferences/{pref_key}`（强类型数值边界校验）、`GET /settings/preferences/export`（仅非敏感偏好）。
  - 健康摘要：`GET /settings/overview`（加密主密钥就绪、启用渠道数、偏好完成度）。
- 未配置 `SETTINGS_ENCRYPTION_KEY` 时写加密凭证返回 503 `encryption_not_configured`；读取永不回传明文，仅返回 `enabled`/`configured`/`masked_hint`/`last_tested_at`/`last_test_ok`。
- 单测 `backend/tests/test_user_settings_api.py` 覆盖未登录 401、A/B 用户严格隔离、留空保旧密钥、缺主密钥 503、渠道测试与偏好导出脱敏；auth coverage 补齐 13 条路径。
