# v0.23.0 交付汇总报告 — 多用户全量配置中心

> 规范：`AGENTS.md` §6.1；覆盖 `A22 / F30 / U22`；唯一授权迁移 `0023_user_settings_center`。

## 批次与 Commit

| 编号 | Commit | 关键交付 |
|------|--------|----------|
| A22 | `06e1e20` | 迁移 `0023_user_settings_center`（3 张表）+ ORM 模型、`core/secret_crypto.py`（HMAC-SHA256 认证流加密 + `****a3f9` 掩码）、`services/user_settings_service.py`、`domain/notifier.py`、`alert_rules_engine.py` 用户级偏好扩展、2 个单测 |
| F30 | `3dcb60a` | `api/user_settings.py` 13 条路由（7 渠道、外部 API、5 类偏好、overview、非敏感导出）、`no-store` + auth coverage、A/B 用户隔离单测 |
| U22 | `21bf051` | `/settings` 5 Tab 工作台（概览头、渠道、API、交易默认、哨兵规则、界面偏好）、Nav/⌘K 入口、`useUserPreferences` 全站联动（TodayCockpit / PortfolioStudioPanel / AlertRulesPanel）、前端单测 |

## 安全与红线

- `SETTINGS_ENCRYPTION_KEY` 默认空；未配置时写加密凭证返回 503 `encryption_not_configured`，绝不明文落库或回退全局 `.env` 密钥。
- 读取接口仅返回 `enabled` / `configured` / `masked_hint` / `last_tested_at` / `last_test_ok`；留空更新保留旧密钥；按 `current_user.id` 严格隔离，未登录/匿名本地模式访问个人配置返回 401。
- 未触碰 `ledger_transactions` 账本表与 `screener_presets` 表结构；无 Redis/Celery/numpy/pandas 等重依赖；全部既有默认开关不变；外网测试全 mock。

## 门禁实测

- Alembic 单一 head `0023_user_settings_center`，upgrade/downgrade 往返通过
- `ruff check app tests`、`ruff format --check app tests`、`mypy app` 通过
- `pytest -p no:warnings`：**619 passed / 0 skipped / 0 failed**
- 前端 `npm run typecheck`、`npm run test`（68 文件 / 209 项）、`npm run build`（含 `/settings` 共 16 app 路由 + `_not-found`）通过；`ruff` 284 文件、`mypy app` 145 源文件通过
