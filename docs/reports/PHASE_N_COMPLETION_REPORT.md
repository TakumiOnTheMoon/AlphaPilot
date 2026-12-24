# Phase N 完成报告（组合深水区 + 双源兜底 + 回测进阶 + 登录认证）

- **日期**：2026-12-24
- **授权**：Phase N（组合归因增强、BaoStock 免费备源（opt-in）、ST 涨跌停识别与多标的等权组合回测、登录认证与权限隔离）。
- **状态**：**已实现并通过本地质量门禁**；按用户要求**只做本地 commit，未 push、未打 `deploy-v0.6.0`**。
- **Phase M 发布**：已随 `deploy-v0.5.0` 上线（CI run `51508964173` success；Deploy run `51509245181` success，全步骤绿）。
- **迁移**：新增 `0010_users_auth`（`users` 表；严格支持 `0010↔0009` 升降级）；其余无新迁移（复用 `0009_ledger_csv_import` 的 `source`/`external_ref`）。
- **红线延续**：`ledger_transactions` 唯一真相源（只增/冲正）；无 `eval`/`exec`；不修改 `docs/decisions/` 历史 ADR；CI/`pytest -q` 锁死 Mock、零外网请求；未接任何券商接口。

## 1. Stage N-1：CSV 非成交流水扩展 + 行业/基准归因

### 1.1 CSV 解析器（`backend/app/domain/csv_import.py`）
- 新增非成交方向：**`DIVIDEND`（现金分红）** 与 **`SPLIT`（送股/转增/红股）**；别名：`现金分红/红利入账/股息/派息/分红` → DIVIDEND，`送转股/转股/转增/红股/BONUS_SHARE/SPLIT` → SPLIT。
- 校验强化：分红须有金额（`quantity>0` 且 `每股分红 price>0`）；送转须有数量（送转比例 `quantity>0`）且**单价必须为 0**（空值按 0 接受）；表头新增 `每股分红/每股红利/每股股息` 别名。
- `compute_import_hash` 指纹覆盖 `side`，分红/送转与成交行互不碰撞。
- 落账（`POST /api/v1/portfolio/import/commit`）：`tx_type = DIVIDEND/SPLIT`，单事务原子 + 幂等去重（重复上传跳过）；`business_time` 统一为交易日 09:30 Asia/Shanghai（UTC 存储）。

### 1.2 归因增强（`backend/app/domain/portfolio.py` + `GET /api/v1/portfolio/attribution`）
- **分红计入贡献**：`contribution = 已实现盈亏 + 现金分红 + 未实现盈亏 - 累计费用`；送转由账本重放增加股数、摊薄每股成本、不虚增现金。
- **行业权重**：按 `security_master.industry` 聚合（缺失归入 `未分类`），返回 `industry_weights`。
- **基准对比**（新增 `build_portfolio_equity_series` + `compute_benchmark_comparison` 纯函数）：
  - 组合期间总权益曲线 = 累计投入成本 + 现金流 + 持仓市值（逐日按账本前缀重放 + 最新可用收盘价，缺失前值填充）；
  - `portfolio_total_return_pct`、`benchmark_total_return_pct`（基准买入持有）、`excess_return_pct`、`portfolio_max_drawdown_pct`、`benchmark_max_drawdown_pct`；
  - 基准解析：`benchmark_security_id` 显式指定，否则取 `AKSHARE_SYNC_INDICES` 中首个存在的指数；
  - `PortfolioState` 新增 `invested_cost` 字段（BUY/RIGHTS 累加）。
- 前端 `/portfolio`：新增原生 SVG `IndustryWeightChart` 与 `BenchmarkCompareCard`；`CsvImportPanel` 显示方向徽章（买入/卖出/分红/送转）并更新说明；`AttributionCard` 展示分红行。

## 2. Stage N-2：BaoStock 免费双源兜底（opt-in，默认关闭）

- 新增 `backend/app/providers/baostock_provider.py`（统一 `MarketDataProvider` 契约）：
  - `get_daily_bars` / `get_index_daily_bars`（`query_history_k_data_plus`，复权映射 none→3 / qfq→2 / hfq→1）、`list_instruments`、`trading_days`；
  - 保守 `disclosed_at`（交易日 17:00 Asia/Shanghai）；`tradestatus=0` 标记 `suspended`；
  - 复用 `ProviderInvoker`（超时/重试/限流）+ `BAOSTOCK_REQUEST_INTERVAL_SEC` 节流；错误标准化；`health_check` 仅本地检查。
- 启用的三处显式开关：`INSTALL_BAOSTOCK=true` 构建（`pyproject.toml` 新增可选组 `[baostock]`、`Dockerfile` 新增 `ARG INSTALL_BAOSTOCK=false`）、`MARKET_DATA_FALLBACK_PROVIDER=baostock`、主源 `MARKET_DATA_PROVIDER=akshare`。
- 同步降级（`app/worker/market_sync.py`）：仅当主源**某标的**异常时，用备源重试同一窗口；写入 `raw_market_data`/`market_bars(source="baostock")`，按 ADR-0005 与既有来源**双向标记 `is_conflict`**、绝不覆盖 Mock/主源；备源也失败时 `market_sync_runs.errors` 记录 `主源失败: ...; 备源(baostock)失败: ...`。
- `akshare_ingestion._persist_bars` 泛化为可指定 `source`（保留 `persist_akshare_bars` 别名，新增 `persist_source_bars`）。
- 文档：`docs/data-sources.md` §8（启用方式、行为边界、离线验证命令）；env 模板与 `docker-compose.prod.yml` 透传。

## 3. Stage N-3：ST 涨跌停识别 + 多标的等权组合回测

### 3.1 特殊涨跌停（`app/domain/market_rules.py`）
- 新增 `detect_st(name)`（`ST` / `*ST` / `SST` / `S*ST` 前缀）与 `ST_LIMIT_PCT = 5.0`。
- `infer_board_limits(..., name=None)`：主板（或未知板）ST 名称 → **±5%**；科创板/创业板（±20%）/北交所（±30%）ST 维持板块口径；`BoardLimitRule` 新增 `is_st`。
- `validate_market_rules(..., name=None)`：支持 `name` 识别与显式 `is_st` 规则位；**显式 `limit_up_pct/limit_down_pct` 仍优先**；`run_backtest` / `run_parameter_grid` / 回测 API 自动传入 `security_master.name`。

### 3.2 多标的等权组合回测（`app/domain/backtest.py` + `POST /api/v1/backtest/portfolio-run`）
- `run_portfolio_backtest(bars_by_security, ...)`：**2~10 个标的**，默认等权（可选 `weights`），各标的按分得资金独立执行确定性回测（T+1、涨跌停含 ST、停牌跳过、完整费用模型、`is_point_in_time_available`）；
- 输出 `PortfolioBacktestResult`：合并净值曲线（逐日求和、缺失前值填充）、组合 `BacktestMetrics`（总收益/年化/最大回撤/夏普/卡玛/胜率）、各标的 `PortfolioSymbolResult`（权重、分配资金、期末权益、收益率、**贡献（总组合百分点）**、交易次数、涨跌停阈值、板块）、可选基准 `BenchmarkComparison`；
- API `POST /api/v1/backtest/portfolio-run`：只读（不写 `backtest_runs`、不写账本），校验 2~10 且不重复、缺标 404、区间/参数非法 422。

### 3.3 前端 `/backtest`
- 顶部新增 Tab：「单标的回测」/「**多标的等权组合**」；新增 `PortfolioBacktestPanel`（多选标的 ≤10、策略与参数、初始资金/费率/滑点、可选基准指数、提交后展示组合指标、组合 vs 基准 `EquityCurveChart`、各标的贡献表）。

## 4. Stage N-4：登录认证与权限隔离（`AUTH_REQUIRED` 默认 `false`）

- **配置**：`AUTH_REQUIRED` / `AUTH_SECRET_KEY` / `AUTH_COOKIE_NAME`（默认 `alphapilot_session`）/ `AUTH_COOKIE_SECURE` / `AUTH_TOKEN_EXPIRE_HOURS`。
- **领域纯函数** `app/domain/auth.py`：PBKDF2-HMAC-SHA256 密码哈希（`hash_password` / `verify_password`，恒定时间比对）、HMAC-SHA256 签名会话令牌（`sign_token` / `verify_token`，过期/篡改/错密钥拒绝）；无第三方依赖。
- **数据**：`users` 表（`id`/`username` 唯一/`password_hash`/`role`/`is_active`）+ 迁移 `0010_users_auth`；CLI `python -m app.worker.create_admin` 幂等创建/更新管理员（密码取 `ADMIN_PASSWORD` 或交互输入，**绝不回显/落库明文**）。
- **API**：`POST /api/v1/auth/login`（签发 HttpOnly + SameSite=Lax 会话 Cookie，`secure` 可配）、`POST /api/v1/auth/logout`、`GET /api/v1/auth/me`。
- **权限矩阵**（`AUTH_REQUIRED=true` 时未登录返回 `401 unauthorized`）：自选股写操作、告警规则增删改/评估/站内已读、账本全部读写（accounts / ledger / reverse / positions）、CSV 预览/导入、收益归因、AI 简报写、系统 `sync-now` / `backfill` / `sync-runs`。公开只读：`/health`、`/ready`、`/system/data-source`、`/market/overview`、`/securities*`、`/data-health`、告警/账本 GET 中的公开读（规则/事件/研究笔记列表）、回测只读演示。
- **前端**：新增 `/login` 登录页（登录后 `next` 回跳）；`Nav` 顶栏登录状态区（登录按钮 / 用户名 + 退出）；`/portfolio`、`/system`、`/watchlist`、`/alerts` 未登录时显示 `AuthRequiredNotice`（「登录后即可管理自选股、提醒与个人账本」）并隐藏写操作，避免满屏 401。
- `api.ts` 请求默认 `credentials: "include"` 以携带会话 Cookie。

## 5. 验证结果（本地实跑）

| 检查 | 命令 / 范围 | 结果 |
|------|-------------|------|
| Ruff lint | `ruff check app tests` | All checks passed |
| Ruff format | `ruff format --check app tests` | 93 files already formatted |
| Mypy | `mypy app` | Success: no issues found in 60 source files |
| Alembic | `alembic heads` / `upgrade head --sql` | 单一 head `0010_users_auth`；0009→0010 DDL 正确（`CREATE TABLE users` + `uq_users_username`） |
| 后端单测（无 PG） | `pytest -m 'not integration'` | **123 passed**（43 项 PG 集成 + 1 项 DB 依赖用例待 CI 的 PostgreSQL） |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test -- --run` | **64 passed（20 文件）** |
| 前端 build | `npm run build` | 成功（10 路由，含 `/login`） |

## 6. 已知局限

- ST 仅识别名称前缀；创业板/科创板/北交所 ST 维持板块 20%/30% 口径（真实规则）。
- 组合回测按标的独立模拟（资金互不往来）；各标的按分得资金买整手，零头现金保留在各标的曲线中。
- 基准对比的组合收益为「累计投入成本」口径；回撤基于逐日（联合日期）估值曲线。
- 登录为单用户管理员模式；`users.username` 唯一约束与 `user_id` 归属字段为后续多用户隔离预留（个人数据尚未按用户隔离）。
- BaoStock 需手动 `INSTALL_BAOSTOCK=true`；未安装时兜底不生效且 `health_check` 仅本地报告未安装。

## 7. 下一步建议

1. 用户醒来后验收并运行 `git push origin main` → 等 CI（含 43 项 PG 集成、0009↔0010 升降级）→ 打 `deploy-v0.6.0` 发布。
2. 线上开启登录：`AUTH_SECRET_KEY`（≥32 位随机）+ `AUTH_REQUIRED=true` → `docker compose exec backend python -m app.worker.create_admin` → 重启 backend。
3. 可选：启用 BaoStock 兜底（`INSTALL_BAOSTOCK=true` 重建 + `MARKET_DATA_FALLBACK_PROVIDER=baostock`）。
4. 可选：多用户个人数据隔离、更多组合策略（含基准对冲/再平衡）。

