# Phase U 完成报告 — 权限收口、Telegram 实时告警、安全中心、组合策略回测与数据导出

> 状态：**本地完成，待验收**；仅本地 commit（未 push、未打 deploy tag）。
> 基线：`deploy-v0.11.0`（`ba2787a`，迁移 `0017_sync_job_runs`）。
> 规范：`AGENTS.md > README.md > docs/`；红线 R1–R8 全程保持。

## 0. 交付摘要

| Stage | 内容 | 状态 |
|------|------|------|
| Stage 1 | 后端全量路由权限审计与 `require_auth` 收口；前端未登录重定向 `/login?next=`（防开放重定向）、⌘K/搜索禁用 | ✅ |
| Stage 2 | 标准库 Telegram Bot 通知（可注入 transport，默认关闭/零外网）；自动同步摘要；实时报价价格类告警内存冷却 + 站内 `alert_events` + 可选推送；状态/测试 API 与 `/system` 卡片 | ✅ |
| Stage 3 | 迁移 `0018_auth_sessions_audit`（`auth_sessions` + `auth_audit_logs`）；会话服务端跟踪/吊销/一键退出其他设备；登录/2FA/Passkey/登出审计；`/settings/security` 会话管理与时间线 | ✅ |
| Stage 4 | `portfolio_strategy_backtest.py` 组合策略权重合成（2~5 条、共同交易日、相关性矩阵）+ 双参数敏感性热力图（≤6×6、高原/孤立尖峰分析）；API 与 `/backtest` 组合合成/热力图视图 | ✅ |
| Stage 5 | 受保护 CSV 导出（账本/自选/回测，公式注入转义）；`/portfolio`、`/watchlist`、`/backtest` 导出按钮；文档与全量门禁 | ✅ |

## 1. Stage 1：路由权限收口 + 未登录重定向

- 权限模型：
  - `AUTH_REQUIRED=false` 保持本地单用户放行语义；
  - `AUTH_REQUIRED=true` 时，除白名单（`/health`、`/ready`、`/auth/me`、`POST /auth/login`、`POST /auth/logout`、`POST /auth/passkey/login/options|verify`、`POST /auth/2fa/verify-login`）与拥有独立 `X-Ingest-Token` 校验的 `POST /market/quotes/ingest` 外，全部业务路由统一挂载 `require_auth`（401 `unauthorized`）；安全设置/会话/导出等强认证接口使用 `require_authenticated_user`。
  - 全量 97 条路由审计见附录（由 `backend/app/api` AST 自动生成，业务路由无遗漏）。
- 后端测试：新增 `tests/test_auth_coverage.py`（49 条受保护路由参数化 401 + 白名单可达 + ingest 独立 token 语义 + `AUTH_REQUIRED=false` 基线放行）。
- 前端：
  - 新增 `lib/auth-redirect.ts`：`isSafeNextPath`/`sanitizeNextPath`（仅允许 `/` 开头、拒绝 `//`、`/\` 与控制字符）/`buildLoginHref`；
  - 新增 `components/AuthGate.tsx` 并接入 `app/layout.tsx`：`auth_required=true && !authenticated` 时重定向至 `/login?next=<原路径+查询>`，锁定态不渲染受保护页面；
  - `/login` 登录成功跳转前清理 `next`；`CommandPalette` 在未登录保护态下禁用 ⌘K/Ctrl+K、顶栏事件与股票搜索请求；
  - 新增 `frontend/src/test/auth-coverage.test.tsx`（5 项）。

## 2. Stage 2：Telegram 通知 + 实时报价告警联动

- 配置（默认全部安全关闭/空）：`NOTIFY_TELEGRAM_ENABLED=false`、`TELEGRAM_BOT_TOKEN=""`、`TELEGRAM_CHAT_ID=""`、`ALERT_NOTIFY_COOLDOWN_MINUTES=30`。
- `services/notifications.py`（仅标准库 `urllib.request`）：
  - `send_telegram_text(text, transport=...)`：可注入 transport（测试零外网）；缺配置跳过；所有异常吞掉并结构化返回，绝不拖垮主流程；状态接口永不回传 token/chat id；
  - `format_sync_summary`/`notify_sync_result` 汇总裁决状态、触发方式、新增/更新条数、耗时与错误；
  - `notify_alert_triggered(rule, quote)`：按 `rule:{id}:{symbol}` 内存冷却，防同一规则冷却期内重复推送。
- 联动：
  - `services/auto_sync.py` 流水线结束时（仅启用时）调用 `notify_sync_result(run)`；
  - `services/realtime_quotes.py` 新增 `evaluate_realtime_quote_alerts`：报价更新（direct 轮询与 ingest API 均接入）检查启用中的 `PRICE_ABOVE`/`PRICE_BELOW`/`PCT_CHANGE_ABOVE` 规则，内存冷却防重、按分钟幂等键写站内 `alert_events`（证据指向 `market_quotes_realtime`），命中后可选 Telegram 推送；任何错误安全降级不影响报价/推送；
  - `GET /system/notification-status`（脱敏状态）、`POST /system/notification-test`（启用且配置完整才发送，未启用 400 / 缺配置 503 / 发送失败 502）。
- 前端 `/system`：新增 `NotificationStatusCard`（Telegram 状态、Token/Chat ID 是否已配置、告警冷却分钟、发送测试通知按钮）与 `notification-card.test.tsx`（2 项）。
- 测试：后端 `tests/test_notifications.py`（6 项：默认关闭、脱敏状态、注入 transport、失败吞噬、同步摘要、告警冷却、API 错误语义）；PG 集成覆盖实时告警事件与自动同步摘要注入。

## 3. Stage 3：安全中心（活跃会话管理 + 登录审计）

- 迁移 `0018_auth_sessions_audit.py`（`0017 ↔ 0018` 可逆）：
  - `auth_sessions`：`id/user_id/session_id(unique)/ip_address/user_agent/created_at/last_seen_at/expires_at/revoked_at` + `user_id`/`revoked_at` 索引；
  - `auth_audit_logs`：`id/user_id(可空)/event_type/ip_address/user_agent/created_at` + `created_at`/`user_id` 索引；
  - 采用新增会话表而非破坏既有令牌（旧无 `sid` 签名令牌兼容；新会话令牌携带 `sid` 并在 `get_current_user` 校验未吊销/未过期）。
- 服务与 API：
  - `services/auth_sessions.py`：创建会话（UUID sid）、IP/UA 采集、UA 简化、按 60 秒节流刷新 `last_seen_at`、审计写入（失败路径 best-effort，绝不把 401 变 500）；
  - 密码 / Passkey / 2FA 登录、登出均写入 `auth_sessions` 与 `auth_audit_logs`（`login_success`/`login_failed`/`passkey_login`/`totp_verified`/`logout`/`session_revoked`），不记录密码/令牌；
  - `GET /auth/sessions`（当前设备标记、简化 UA、IP、最近活跃/过期）、`DELETE /auth/sessions/{id}`（吊销指定会话，当前会话同时清 Cookie）、`POST /auth/sessions/revoke-others`（保留当前设备）、`GET /auth/audit-logs?limit=30`。
- 前端 `/settings/security`：新增「活跃会话管理」区块（当前设备徽章、IP、简化 UA、最近活跃/过期、单条吊销、一键退出其他设备）与「最近登录记录」时间线表；`session-security.test.tsx`（1 项覆盖列表/吊销/一键退出）。
- 测试：`tests/test_auth_sessions.py`（DB-free 4 项）；`tests/test_pg_phase_u.py` 覆盖迁移往返与双设备登录/吊销/一键退出/登出/审计脱敏。

## 4. Stage 4：组合策略权重合成 + 参数敏感性热力图

- `backend/app/domain/portfolio_strategy_backtest.py`：
  - `combine_strategy_runs`：2~5 条已保存回测（权重必须为正并自动归一化 100%）、共同交易日对齐、子策略净值归一到 1.0 后加权合成；输出组合净值曲线、总收益/年化/夏普/卡玛/最大回撤/年化波动率/期末净值及子策略日收益相关系数矩阵；
  - `build_parameter_heatmap`：白名单策略双参数网格（每轴 2~6、最多 36 格），逐格调用既有 `run_backtest`（保留 A 股真实规则与防未来函数）；非法组合标记 `valid=false` 并计数；输出每格收益/年化/夏普/卡玛/最大回撤，并分析最优格邻域均值以区分「稳定参数高原」与「孤立尖峰」。
- API（受 `require_auth` 保护、只读不写账本）：
  - `POST /api/v1/backtest/portfolio-combine`（`items:[{run_id,weight}]` 2~5 条）；
  - `POST /api/v1/backtest/param-heatmap`（`security_id/strategy/x_param/x_values/y_param/y_values/metric` 等）。
- 前端 `/backtest`：新增「组合合成」「参数热力图」Tab；
  - `StrategyCombinePanel.tsx`：勾选 2~5 条历史回测、滑块/数字权重（显示归一化%）、180ms 自动重算、SVG 组合净值曲线、KPI 卡片、子策略表与相关性矩阵；
  - `ParameterHeatmap.tsx` + `ParameterHeatmapPanel.tsx`：原生 SVG 热力图，切换夏普/年化/最大回撤，悬停显示精确参数与指标（`tabular-nums`），高原/尖峰徽章，6×6 上限提示。
- 测试：`tests/test_portfolio_strategy_backtest.py`（5 项）；`test_pg_phase_u_export.py` 覆盖组合合成/热力图 API 与 6×6 上限；`phase-u-backtest.test.tsx`（3 项）。

## 5. Stage 5：安全 CSV 导出 + 文档 + 全量门禁

- `domain/export.py`：`csv_safe` 对所有字符串单元格以 `=`、`+`、`-`、`@`（及制表/回车）开头时前缀 `'` 转义；数字/布尔/None 保持类型语义；`render_csv` 使用标准库 `csv.writer`（LF、引号/换行安全）。
- `api/export.py`（全部 `require_auth`，`text/csv; charset=utf-8` + `attachment` + `nosniff`）：
  - `GET /api/v1/export/ledger.csv?account_id=`：账本只增流水（含账户/证券/冲正标记/来源），只读；
  - `GET /api/v1/export/watchlist.csv`：自选含标签/备注与最新存储行情摘要；
  - `GET /api/v1/export/backtest/{run_id}.csv`：单次回测净值与模拟交易明细（`row_type=equity|trade`），不存在 404。
- 前端：`downloadCsv`（`credentials: include`，blob 下载，错误结构化抛出）与 `exportLedgerCsv`/`exportWatchlistCsv`/`exportBacktestCsv`；`/portfolio`「导出账本 CSV」、`/watchlist`「导出自选 CSV」、`/backtest` 结果区「导出回测 CSV」。
- 文档：更新 `.env.example`（Telegram 配置）、`README.md`、`docs/HANDOFF_CONTEXT.md`、`docs/README.md`、`AGENTS.md`，新增本报告。

## 6. 本地门禁结果

| 检查 | 实际结果 |
|------|----------|
| `ruff check app tests` | All checks passed |
| `ruff format --check app tests` | **161 files already formatted** |
| `mypy app` | Success: no issues found in **95 source files** |
| Alembic（全新 PG16 临时 schema） | `upgrade head` → `0018_auth_sessions_audit`；`downgrade -1` → `0017_sync_job_runs`；`upgrade head` 再次通过 |
| `pytest -p no:warnings`（全新 PG16 临时 schema，单次运行） | **390 passed / 0 skipped / 0 failed**（19.05s） |
| `npm run typecheck` | 通过 |
| `npm run test` | **39 文件 / 146 项通过** |
| `npm run build` | 成功（13 路由 / 14 页面） |

- 注：既有幂等 seed 测试仅适用于全新 schema；同一 schema 重复整跑会因数据已存在而断言失败，属测试设计既有语义，门禁按全新 schema 单次执行。

## 7. Git 提交记录（仅本地）

- `b4bb8b2` `feat(phase-u): auth gate coverage audit and unauthenticated redirects`
- `7478be0` `feat(phase-u): telegram notification service and realtime quote alert linkage`
- `466e1f9` `feat(phase-u): auth sessions, login audit log and security center management`
- `7965476` `feat(phase-u): strategy combine backtest and parameter sensitivity heatmap`
- `0a848b5` `feat(phase-u): authenticated safe CSV exports and end-to-end tests`
- 文档/报告最终提交：见 `git log` 最后一次 `docs(phase-u)` 提交

## 8. 边界、已知风险与未完成事项

- 全程未接入券商交易接口、未实现自动下单/撤单/调仓、未写入真实账本（R1/R2）；CSV 导出不改 `ledger_transactions`。
- 所有新增能力默认关闭/安全基线：`AUTH_REQUIRED=false`、`NOTIFY_TELEGRAM_ENABLED=false`、CI/本地 `MockMarketDataProvider`、零外网；Telegram 发送仅通过可注入 transport 验证。
- 未引入 Redis/Celery/重型 UI 依赖；未推进 OIDC；未修改 `docs/decisions/` 历史 ADR 原件。
- `auth_sessions` 为单库表跟踪；多副本部署时吊销通过共享 PostgreSQL 即时生效（`get_current_user` 每次校验 `sid`），`last_seen_at` 采用 60 秒节流写；不存储密码/令牌。
- Telegram 通知为 best-effort，无持久化重试队列；冷却表为进程内存（多 worker 场景各进程独立冷却，可后续替换 Redis/DB）。
- CSV 导出单文件上限 10,000 行（账本/自选），超出部分需分段/后续按需调整。
- 既有 Phase T 行为保持：`AUTO_SYNC_ENABLED=false`、`REALTIME_QUOTES_MODE=disabled`；本次未 push、未打 tag，等待验收。

## 附录：全量路由权限审计表（97 条，由 `backend/app/api/*.py` AST 自动生成）

| 方法 | 路径（前缀 `/api/v1`） | 模块 | 依赖 |
|------|------------------------|------|------|

| DELETE | /alerts/rules/{rule_id} | alerts.py | require_auth |
| DELETE | /auth/passkey/{passkey_id} | auth_passkey.py | require_authenticated_user |
| DELETE | /auth/sessions/{session_id} | auth_sessions.py | require_authenticated_user |
| DELETE | /backtest/presets/{preset_id} | backtest.py | require_auth |
| DELETE | /market/screener/presets/{preset_id} | screener.py | require_auth |
| DELETE | /watchlists/items/{item_id} | research.py | require_auth |
| DELETE | /watchlists/items/{item_id}/tags/{tag} | research.py | require_auth |
| GET | /accounts | ledger.py | require_auth |
| GET | /ai/notes | ai.py | require_auth |
| GET | /alerts/events | alerts.py | require_auth |
| GET | /alerts/rules | alerts.py | require_auth |
| GET | /auth/2fa/status | auth_mfa.py | require_authenticated_user |
| GET | /auth/audit-logs | auth_sessions.py | require_authenticated_user |
| GET | /auth/me | auth.py | PUBLIC |
| GET | /auth/passkey/list | auth_passkey.py | require_authenticated_user |
| GET | /auth/sessions | auth_sessions.py | require_authenticated_user |
| GET | /backtest/presets | backtest.py | require_auth |
| GET | /backtest/runs | backtest.py | require_auth |
| GET | /backtest/runs/compare | backtest.py | require_auth |
| GET | /backtest/runs/{run_id} | backtest.py | require_auth |
| GET | /backtest/strategies | backtest.py | require_auth |
| GET | /data-health | research.py | require_auth |
| GET | /digest/list | digest.py | require_auth |
| GET | /digest/{trade_date} | digest.py | require_auth |
| GET | /export/backtest/{run_id}.csv | export.py | require_auth |
| GET | /export/ledger.csv | export.py | require_auth |
| GET | /export/watchlist.csv | export.py | require_auth |
| GET | /health | routes.py | PUBLIC |
| GET | /ledger/transactions | ledger.py | require_auth |
| GET | /market/overview | research.py | require_auth |
| GET | /market/quotes/latest | quotes.py | require_auth |
| GET | /market/quotes/stream | quotes.py | require_auth |
| GET | /market/screener | screener.py | require_auth |
| GET | /market/screener/presets | screener.py | require_auth |
| GET | /market/search | research.py | require_auth |
| GET | /mcp/tools | ai.py | require_auth |
| GET | /portfolio/accounts | portfolio_accounts.py | require_auth |
| GET | /portfolio/attribution | portfolio.py | require_auth |
| GET | /portfolio/correlation | correlation.py | require_auth |
| GET | /portfolio/journal-stats | journal.py | require_auth |
| GET | /portfolio/positions | ledger.py | require_auth |
| GET | /portfolio/reconciliation-report | reconciliation.py | require_auth |
| GET | /portfolio/risk-report | portfolio_risk.py | require_auth |
| GET | /portfolio/summary | portfolio_accounts.py | require_auth |
| GET | /ready | routes.py | PUBLIC |
| GET | /securities | research.py | require_auth |
| GET | /securities/{security_id} | research.py | require_auth |
| GET | /securities/{security_id}/bars | research.py | require_auth |
| GET | /securities/{security_id}/chart-data | chart.py | require_auth |
| GET | /system/data-source | system_sync.py | require_auth |
| GET | /system/notification-status | system_sync.py | require_auth |
| GET | /system/sync-runs | system_sync.py | require_auth |
| GET | /system/sync-status | system_sync.py | require_auth |
| GET | /watchlists | research.py | require_auth |
| PATCH | /alerts/rules/{rule_id} | alerts.py | require_auth |
| PATCH | /watchlists/items/{item_id} | research.py | require_auth |
| POST | /accounts | ledger.py | require_auth |
| POST | /ai/brief | ai.py | require_auth |
| POST | /alerts/evaluate | alerts.py | require_auth |
| POST | /alerts/events/{event_id}/read | alerts.py | require_auth |
| POST | /alerts/rules | alerts.py | require_auth |
| POST | /auth/2fa/disable | auth_mfa.py | require_authenticated_user |
| POST | /auth/2fa/enable | auth_mfa.py | require_authenticated_user |
| POST | /auth/2fa/setup | auth_mfa.py | require_authenticated_user |
| POST | /auth/2fa/verify-login | auth_mfa.py | PUBLIC |
| POST | /auth/login | auth.py | PUBLIC |
| POST | /auth/logout | auth.py | PUBLIC |
| POST | /auth/passkey/login/options | auth_passkey.py | PUBLIC |
| POST | /auth/passkey/login/verify | auth_passkey.py | PUBLIC |
| POST | /auth/passkey/register/options | auth_passkey.py | require_authenticated_user |
| POST | /auth/passkey/register/verify | auth_passkey.py | require_authenticated_user |
| POST | /auth/sessions/revoke-others | auth_sessions.py | require_authenticated_user |
| POST | /backtest/grid-search | backtest.py | require_auth |
| POST | /backtest/monte-carlo | backtest.py | require_auth |
| POST | /backtest/param-heatmap | backtest.py | require_auth |
| POST | /backtest/portfolio-combine | backtest.py | require_auth |
| POST | /backtest/portfolio-run | backtest.py | require_auth |
| POST | /backtest/presets | backtest.py | require_auth |
| POST | /backtest/runs | backtest.py | require_auth |
| POST | /backtest/walk-forward | backtest.py | require_auth |
| POST | /digest/generate | digest.py | require_auth |
| POST | /ledger/transactions | ledger.py | require_auth |
| POST | /ledger/transactions/{tx_id}/reverse | ledger.py | require_auth |
| POST | /market/correlation | correlation.py | require_auth |
| POST | /market/quotes/ingest | quotes.py | PUBLIC |
| POST | /market/screener/presets | screener.py | require_auth |
| POST | /market/screener/score | screener.py | require_auth |
| POST | /mcp/rpc | ai.py | require_auth |
| POST | /portfolio/accounts | portfolio_accounts.py | require_auth |
| POST | /portfolio/import/commit | portfolio.py | require_auth |
| POST | /portfolio/import/preview | portfolio.py | require_auth |
| POST | /system/auto-sync/run | system_sync.py | require_auth |
| POST | /system/backfill | system_sync.py | require_auth |
| POST | /system/notification-test | system_sync.py | require_auth |
| POST | /system/sync-now | system_sync.py | require_auth |
| POST | /watchlists/items | research.py | require_auth |
| POST | /watchlists/items/{item_id}/tags | research.py | require_auth |
