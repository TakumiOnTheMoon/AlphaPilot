# S01 交付报告 — 游客权限收紧至公开只读白名单（Default Deny）

> 规范：`AGENTS.md` §6.1；Commit `security(S01): lock down guest access to public read-only allowlist`。
> 红线：零新增迁移、零重依赖、未触碰 `ledger_transactions` 表结构、默认开关不变。

## 核心原则

`AUTH_REQUIRED=true` 时采用 **Default Deny**：全量 **175 条**路由中，**10 条**位于明确白名单，其余 **165 条**全部强制 `require_auth` 或 `require_authenticated_user`，匿名请求统一返回 `401 Unauthorized`（`detail.error.code = "unauthorized"`）。

### 公开白名单（10 条，仅极简存活状态与认证入口）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 仅 `{"status":"ok"}`，不返回 app/版本/配置细节 |
| GET | `/health/live` | 仅 `{"status":"ok"}`，无 DB 访问 |
| GET | `/api/v1/health` | 仅 `{"status":"ok"}` |
| GET | `/api/v1/health/live` | 仅 `{"status":"ok"}` |
| POST | `/api/v1/auth/login` | 登录 |
| POST | `/api/v1/auth/logout` | 登出 |
| GET | `/api/v1/auth/me` | 登录态探测（不泄露敏感配置） |
| POST | `/api/v1/auth/2fa/verify-login` | 2FA 登录挑战 |
| POST | `/api/v1/auth/passkey/login/options` | Passkey 登录挑战 |
| POST | `/api/v1/auth/passkey/login/verify` | Passkey 登录校验 |

### 需登录路由（165 条，按业务域统计）

| 域 | 路由数 | 示例 |
|----|--------|------|
| `research` | 25 | `/research/regime/analyze`、`/research/factors/ic`、`/research/digest/preview` |
| `portfolio` | 25 | `/portfolio/backtest`、`/portfolio/correlation-risk`、`/portfolio/black-litterman`、`/portfolio/monte-carlo` |
| `backtest` | 23 | `/backtest/runs`、`/backtest/grid-search`、`/backtest/report/export.md` |
| `auth` | 18 | `/auth/sessions`、`/auth/2fa/setup`、`/auth/passkey/register/*` |
| `system` | 14 | `/system/auto-sync/run`、`/system/sync-now`、`/system/diagnostics/*`、`/system/data-health` |
| `settings` | 12 | `/settings/channels*`、`/settings/api-keys*`、`/settings/preferences*`、`/settings/overview` |
| `market` | 11 | `/market/overview`、`/market/quotes/ingest`、`/market/screener*` |
| `alerts` | 8 | `/alerts/rules*`、`/alerts/sentinel/evaluate`、`/alerts/events*` |
| `watchlists` / `securities` | 10 | `/watchlists/items*`、`/securities/{id}/bars` |
| `digest` / `export` / `ledger` / `notifications` / `reports` / `accounts` / `ai` / `mcp` | 21 | 全部导出、账本、推送、周期报告与 AI/MCP 接口 |
| 详细就绪探针与根路径 | 10 | `/ready`、`/health/ready`、`/api/v1/ready`、`/api/v1/health/ready`、`/data-health` 等 |

## 关键变更

- `backend/app/api/routes.py`：`/health`、`/api/v1/health` 精简为 `{"status":"ok"}`；`/ready`、`/health/ready` 及对应 `/api/v1/*` 详细探针接入 `require_auth`（不再向游客暴露 Alembic revision、数据库类型或错误明细）。
- `backend/app/api/quotes.py`：`POST /market/quotes/ingest` 接入 `require_auth`，保留 `X-Ingest-Token` 双重校验，杜绝匿名推送。
- `backend/tests/test_auth_coverage.py`：重写为**白名单校验 + 动态全路由 401 断言**（遍历 `app.routes`，未来任何新增路由若既不在白名单又未挂载认证依赖，CI 直接失败）。
- 前端游客态：`hooks/useGuestLock.ts` 统一探测登录态；`Nav.tsx`（锁定写/同步/配置入口并隐藏受保护导航、跳过私有轮询）、`TodayCockpit.tsx`、`PortfolioStudioPanel.tsx`、`AlertRulesPanel.tsx`、`SettingsCenter.tsx`、`/diagnostics` 均先确认登录态再请求私有接口，未登录显示温和「登录以解锁」提示，不产生满屏 401。
- 同步更新 `docs/openapi.json` 与 `frontend/src/lib/openapi-types.ts`（CI 契约漂移检查保持通过）。

## 门禁

- `ruff check app tests`、`ruff format --check app tests`、`mypy app` 通过
- `pytest -p no:warnings`：**680 passed / 0 skipped / 0 failed**（含 165 条动态匿名 401 断言）
- `npm run typecheck`、`npm run test`、`npm run build` 与 OpenAPI/TS 漂移检查通过
