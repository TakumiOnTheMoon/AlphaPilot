# Phase O 完成报告（可选 TOTP 2FA + Passkey 登录 + 交易日志统计 + 扩展告警规则 + 选股器）

- **日期**：2026-12-24
- **授权**：Phase O（可选的 TOTP 两步验证与 Passkey / WebAuthn 通行密钥；持仓账本 FIFO 交易日志统计与区间切换；MA_CROSS / VOLUME_SPIKE 观察规则；只读选股器）。
- **状态**：**已实现并通过本地质量门禁**；按用户要求**只做本地 commit，未 push、未打 `deploy-v0.7.0`**。
- **迁移**：新增 `0011_auth_mfa_passkeys`（`users` 表新增 `totp_enabled`/`totp_secret_encrypted`/`totp_verified_at`/`recovery_codes_hashes` + `user_passkeys` 表；严格支持 `0011↔0010` 升降级）。其余复用既有表结构。
- **红线延续**：`ledger_transactions` 唯一真相源（只增/冲正）；无 `eval`/`exec`；不修改 `docs/decisions/` 历史 ADR；CI/`pytest -q` 锁死 Mock、零外网请求；未接任何券商接口；2FA/Passkey 均为**可选增强**，不启用时账号密码登录行为不变。

## 1. Stage O-1：可选 TOTP 两步验证（2FA）

- **领域纯函数** `backend/app/domain/totp.py`：RFC 6238 TOTP（HMAC-SHA1、30s 步长、6 位、±1 步窗口校验）、`generate_secret`（Base32）、`otpauth_uri`（供验证器 App 手动添加）、一次性恢复码生成与哈希校验；常量时间比对。
- **存储**：`users` 新增 `totp_enabled`、`totp_secret_encrypted`（以 `AUTH_SECRET_KEY` 派生密钥加密，绝不明文入库）、`totp_verified_at`、`recovery_codes_hashes`（恢复码仅存哈希）；新增 `user_passkeys` 表（见 O-2）。
- **API**（`backend/app/api/auth_mfa.py`）：`GET /api/v1/auth/2fa/status`、`POST /api/v1/auth/2fa/setup`（生成待绑定密钥）、`POST /api/v1/auth/2fa/enable`（校验 6 位码后启用并一次性返回恢复码）、`POST /api/v1/auth/2fa/disable`（需密码或动态码/恢复码）、`POST /api/v1/auth/2fa/verify-login`（第二步校验）。
- **登录两步流程**：`POST /api/v1/auth/login` 在已启用 2FA 时返回 `mfa_required=true` + 一次性 `mfa_challenge_token`（不签发正式会话 Cookie）；前端 `/login` 进入第二步输入 6 位动态码或一次性恢复码，成功后调用 `verify-login` 才完成登录。未启用 2FA 时单步登录与 Phase N 完全一致。
- **前端**：`/login` 增加 2FA 第二步表单；新增 `/settings/security` 页面（TOTP 设置/确认启用/一次性恢复码展示/关闭、恢复码剩余数量）；Nav 登录后新增「安全设置」入口。

## 2. Stage O-2：Passkey / WebAuthn 登录与管理

- **依赖**：`backend/pyproject.toml` 核心依赖新增 `webauthn>=2.5,<4`（纯 Python + `cryptography`，无浏览器外部依赖）。
- **配置**：`WEBAUTHN_RP_ID`（默认 `localhost`）、`WEBAUTHN_RP_NAME`（默认 `AlphaPilot`）、`WEBAUTHN_ORIGIN`（逗号分隔多来源，默认含 `localhost:3000`/`127.0.0.1:3000` 与线上域名）、`WEBAUTHN_CHALLENGE_TTL_SECONDS`（默认 300）。
- **API**（`backend/app/api/auth_passkey.py`，6 个端点）：
  - `POST /api/v1/auth/passkey/register/options` + `register/verify`（登录用户绑定新 Passkey，支持设备名称）；
  - `POST /api/v1/auth/passkey/login/options`（可无用户名/带用户名）+ `login/verify`（校验签名、`sign_count` 防重放、更新 `last_used_at`）；
  - `GET /api/v1/auth/passkey/list`、`DELETE /api/v1/auth/passkey/{id}`。
  - **单次使用挑战存储**（TTL 过期、用后即焚）+ `sign_count` 单调递增重放防护。
- **前端**：新增零依赖 `frontend/src/lib/webauthn-browser.ts`（base64url↔ArrayBuffer、`PublicKeyCredential` 可用性探测、创建/获取凭据封装）；`/login` 增加「使用 Passkey 登录」按钮（浏览器不支持时自动隐藏并提示）；`/settings/security` 支持添加/命名/列出/解绑 Passkey。
- **上线启用**（线上 HTTPS 域名）：设置 `WEBAUTHN_RP_ID=alpha.takumionthemoon.top`、`WEBAUTHN_RP_NAME=AlphaPilot`、`WEBAUTHN_ORIGIN=https://alpha.takumionthemoon.top`（`docker-compose.prod.yml` 与 `.env.production.example` 已透传/注释）。未配置时默认值对本地 `localhost:3000` 可用。

## 3. Stage O-3：持仓账本 FIFO 交易日志统计 + 区间切换 + CSV 导出

- **领域纯函数** `backend/app/domain/journal.py`（`compute_journal_stats`、`range_start`、`ClosedTrade`、`JournalStats`）：
  - 以 `replay_transactions` 同一批账本事实为输入，按 **FIFO（先进先出）** 将每笔 `SELL` 与多头 `BUY/RIGHTS` 批次配对得到**已平仓交易**（开仓/平仓时间、数量、成本价、卖出价、盈亏、费用、持仓天数、收益率）；`SPLIT` 摊薄成本、`DIVIDEND/FEE` 不计入开平仓、`REVERSAL` 与原被冲正事实跳过；部分平仓按批次拆成多条已平仓交易。
  - 统计指标：`closed_trade_count`、`win_rate_pct`（胜率）、`profit_loss_ratio`（盈亏比 = 平均盈利 / |平均亏损|）、`avg_holding_days`、`max_win`/`max_loss`、`avg_win`/`avg_loss`、`realized_pnl`、`total_fees`、`dividends`、`turnover_ratio`（换手 = 买卖成交额 / 累计投入成本）、`fee_ratio_pct`（费用率 = 累计费用 / 买入成交额）、`open_position_count` 与已平仓交易明细。
  - **区间切换**：`ALL / 1M / 3M / 6M / YTD / 1Y`（`since` 参数按平仓时间过滤统计口径，FIFO 批次仍基于全量历史以保证配对正确）。
- **API**：`GET /api/v1/portfolio/journal-stats?account_id=&range=&trade_limit=`（`require_auth`；返回 `range`/`range_label`/全部指标/`trades`/`note`；非法 `range` 返回 422）。
- **前端**（`/portfolio`）：新增 `JournalStatsCard` 组件（12 项指标卡 + 区间切换条 + 已平仓交易表 + 说明）；账本流水区新增**客户端 CSV 导出**（仅导出当前已加载的流水行，无新增服务端接口）。

## 4. Stage O-4：扩展告警规则 + 只读选股器

### 4.1 新增观察规则（纯函数，复用既有评估器/通知/证据链）

- `app/db/enums.py` 的 `AlertRuleType` 新增 `MA_CROSS`、`VOLUME_SPIKE`；
- `app/api/alerts_schemas.py` 白名单与参数校验：`MA_CROSS` 需 `fast_window < slow_window`（≤250），`VOLUME_SPIKE` 需 `lookback`（2–120）与 `ratio>0`；均要求 `security_id`；
- `app/domain/alerts.py`：`AlertBarInput` 新增 `volume`；新增 `_evaluate_ma_cross`（最近一根已披露 bar 上快线跨越慢线 → 金叉/死叉）与 `_evaluate_volume_spike`（当日成交量 ≥ 前 `lookback` 日均量 × `ratio` 倍量比）；沿用 `is_point_in_time_available` 防未来函数、冷却期、幂等键与 `EvidenceRef`（`close` / `volume`）；
- `app/worker/alert_job.py` 透传 `volume`；前端 `alert-form.ts` / `/alerts` 表单新增两种类型与「扩展参数」输入及校验。

### 4.2 只读选股器

- **数据**：仅基于已入库、已披露、非冲突的未复权日线（`market_bars`）与 `security_master`；**不联网、不调用 Provider、不写账本/不触发交易**。
- **API**（`app/api/screener.py`，`GET /api/v1/market/screener`）：板块（主板/创业板/科创板/北交所，`include_st`/`only_st`）、涨跌幅区间、N 日动量（默认 20 日）、站上/低于 MA20、行业过滤、排序字段（`change_pct`/`momentum_pct`/`close`/`score`）与方向、分页；`as_of` 与确定性 `score`（0–100，仅用于排序，非投资建议）；`domain/screener.py` 为可单测的纯函数（`sort_candidates`/`paginate`/`screen_score`）。
- **前端**：新增 `/screener` 页面（筛选表单 + 结果表 + 质量徽章 + 「加入自选」，未登录仅可浏览、加入自选需登录）与 Nav「选股器」入口。

## 5. 质量门禁（本地）

- `ruff check app tests`：All checks passed；`ruff format --check`：105 文件。
- `mypy app`：67 source files，0 error。
- `alembic heads`：`0011_auth_mfa_passkeys (head)`；`alembic upgrade head --sql` 生成 0010→0011 升级 SQL 正常。
- `pytest -m 'not integration'`（后端）：**156 passed**（含 `test_totp.py`、`test_passkey.py`、`test_journal.py`、`test_screener.py`、`test_alerts_domain.py` 新增用例）。
- 前端：`tsc --noEmit` 通过；`vitest run` **21 文件 / 76 测试通过**；`next build` 成功（新增路由 `/screener`、`/settings/security`，`/login`、`/portfolio`、`/alerts` 更新）。
- 集成测试（`-m integration`）：本地无 PostgreSQL，PG 用例（`test_pg_phase_o.py` 含 0011 迁移往返、TOTP 两步登录、Passkey 注册/登录/解绑、journal-stats/screener API）仅在 CI 运行。

## 6. 上线启用步骤（2FA / Passkey 均为可选）

1. 迁移：`alembic upgrade head`（至 `0011_auth_mfa_passkeys`）。
2. 2FA：无需额外环境变量；登录后在「安全设置」(`/settings/security`) 扫码/手动密钥绑定验证器并保存恢复码。
3. Passkey（HTTPS 域名）：`.env.production` 中设置 `WEBAUTHN_RP_ID=alpha.takumionthemoon.top`、`WEBAUTHN_RP_NAME=AlphaPilot`、`WEBAUTHN_ORIGIN=https://alpha.takumionthemoon.top`；重启后端容器；登录后在「安全设置」添加 Passkey，之后 `/login` 可用「使用 Passkey 登录」。

## 7. 已知边界

- 2FA/Passkey 为可选增强，不影响既有账号密码登录；未启用时 `/api/v1/auth/login` 行为与 Phase N 相同。
- 交易日志统计为 FIFO 口径（与 `/portfolio/positions` 的加权平均口径不同，二者分别标注），不含分红摊入单笔平仓收益；分红在统计中单独列示。
- 选股器无实时行情，基于最近已入库日线；`score` 仅为排序辅助，不构成投资建议。
- 未 push、未打 tag `deploy-v0.7.0`（按用户要求本地提交）。

