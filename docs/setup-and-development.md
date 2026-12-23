# 开发与环境搭建（Setup & Development）

> 规范优先级：AGENTS.md > README.md > docs/。Phase A 交付。技术栈依据 ADR-0001；数据库依据 ADR-0003（PostgreSQL）。

## 1. 仓库结构（Phase A）

```text
AlphaPilot/
├── backend/                 # FastAPI 模块化单体
│   ├── app/core/            # 配置(pydantic-settings)、日志、错误
│   ├── app/db/              # SQLAlchemy 模型(Base/session/models/enums)
│   ├── app/domain/          # 数据质量与时序校验
│   ├── app/providers/       # MarketDataProvider 契约 + governance + Mock
│   ├── app/worker/          # APScheduler 调度边界 + 任务运行器 + 采集
│   ├── app/api/             # /health, /ready
│   ├── alembic/             # 迁移（首版 0001_initial_schema）
│   └── tests/               # pytest（单元 + PG 集成）
├── frontend/                # Next.js(App Router)+TS+Tailwind 最小壳（系统状态页）
├── docker-compose.yml       # 仅 postgres 服务（本地可选）
├── .env.example             # 环境变量模板（不含真实密钥）
└── .github/workflows/ci.yml # CI（含 PostgreSQL service）
```

## 2. 数据库（PostgreSQL，ADR-0003）

- 正式目标库为 PostgreSQL。**SQLite 不得用于冒充 PG 兼容**（仅可作可选轻量测试）。
- 本地启用（需 Docker，可选）：`docker compose up -d`（仅 postgres）。
- 环境变量：`DATABASE_URL=postgresql+psycopg://alphapilot:alphapilot@localhost:5432/alphapilot`。

## 3. 后端运行与验证（本地）

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m ruff format --check app tests
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest -q
# 需 PostgreSQL 时：
#   $env:DATABASE_URL='postgresql+psycopg://alphapilot:alphapilot@localhost:5432/alphapilot'
#   .\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
#   .\.venv\Scripts\python.exe -m pytest -q -m integration
```

## 4. 前端运行与验证

```powershell
cd frontend
npm install
npm run typecheck
npm run test
npm run build
```

## 5. 环境变量

见根 `.env.example`（脱敏模板）。本地复制为 `.env.local`（gitignore）。

## 6. Phase B 本地联调（Mock 数据）

```powershell
# 1) 启动 PostgreSQL（需 Docker；或自备 PG）并设置 DATABASE_URL（.env.local）
# 2) 迁移
cd backend; .\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
# 3) 幂等写入 Mock 演示数据（15 股 + 3 指数 × 130 交易日 + 质量/冲突样本）
.\.venv\Scripts\python.exe -m app.worker.seed_mock
# 4) 启动后端
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
# 5) 启动前端（另一个终端）
cd ..\frontend; npm run dev   # http://localhost:3000
```

前端页面：`/`（市场总览）、`/securities`（搜索）、`/watchlist`（自选）、`/securities/[id]`（详情+K线+溯源）、`/system`（数据健康）。
界面为 **Mock Data** 演示数据，非真实行情。

## 7. Phase C 账本与持仓派生（本地）

- 迁移增加到 `0003_portfolio_ledger`（`accounts`、`ledger_transactions`）；`alembic upgrade head` 会自动应用 0001→0003，CI 的 `downgrade -1` 覆盖 0003↔0002。
- 账本仅记录用户手工录入的流水，持仓由 `app/domain/ledger.py` 按时间序实时派生；估值使用 Mock 行情（`data_source: "mock"`）。
- API：`/api/v1/accounts`、`/api/v1/ledger/transactions*`（含 `/{tx_id}/reverse` 审计冲正，无 DELETE）、`/api/v1/portfolio/positions`。

## 8. Phase D AI 证据链与只读 MCP（本地）

- 迁移增加到 `0004_ai_evidence`（`ai_research_notes`，JSONB 证据链/结构化输出）；CI 的 `downgrade -1` 覆盖 `0004↔0003`。
- 默认生成模式为 `deterministic_mock`（本地规则汇总，无真实 LLM API Key、无外部网络依赖）；`as_of` 严格防未来函数，每条结论绑定 `EvidenceRef`。
- API：`POST /api/v1/ai/brief`、`GET /api/v1/ai/notes`、`GET /api/v1/mcp/tools`、`POST /api/v1/mcp/rpc`（仅白名单只读工具 `tools/list`/`tools/call`，无写库/Shell/文件/交易）。
- 前端：个股详情页「AI 研究简报与证据链」卡片、`/system`「MCP 工具白名单」区块。

## 9. Phase E 观察规则与站内提醒（本地）

- 迁移增加到 `0005_alerts_and_notifications`（`alert_rules`/`alert_events`）；CI 的 `downgrade -1` 覆盖 `0005↔0004`。
- 规则类型白名单：`PRICE_ABOVE` / `PRICE_BELOW` / `PCT_CHANGE_ABOVE` / `QUALITY_ALERT`；结构化参数校验，不执行任何用户输入代码；按 `disclosed_at` 防未来函数并支持冷却期与幂等去重。
- 通知仅站内（DB 持久化 `alert_events`）+ 控制台/日志适配器；无 SMTP/Telegram/Webhook 密钥，不触发交易或修改账本。
- API：`/api/v1/alerts/rules*`、`/api/v1/alerts/evaluate`、`/api/v1/alerts/events*`；MCP 只读新增 `get_alert_events`（无规则写工具）。
- 手动扫描：`python -m app.worker.alert_job` 或 `POST /api/v1/alerts/evaluate`；前端提醒中心 `/alerts`。

## 10. Phase F 可选 AKShare 数据源（个人研究/非商用）

- 默认 `MARKET_DATA_PROVIDER=mock`；`akshare` 需显式安装 `pip install -e ".[akshare]"` 并在 `backend/.env.local` 设置 `MARKET_DATA_PROVIDER=akshare`。
- 合规边界见 `docs/data-sources.md` §5：库 MIT ≠ 数据授权，仅限个人研究/学习/非商用、不得对外服务或再分发；付费数据/券商接口一律不接入。
- 手动本地沙盒采集：`python -m app.worker.akshare_ingestion`（或 `run_akshare_ingestion(codes=[("600000", "SH")])`）；经质量校验过滤，与 Mock 冲突时双向标记 `is_conflict`，不覆盖既有记录；故障返回结构化错误并降级 Mock。
- CI 与 `pytest -q` 不安装/不调用真实 AKShare，全部走离线 fixture。

## 11. Phase G 确定性策略与最小回测（本地模拟）

- 迁移增加到 `0006_backtest_runs`；CI 的 `downgrade -1` 覆盖 `0006↔0005`。
- 白名单策略 `MA_CROSS` / `MOMENTUM`（无 eval/exec），按 `disclosed_at` 防未来函数、T 日收盘信号 T+1 开盘成交，计入手续费与滑点，质量非 ok/冲突 bar 跳过。
- 回测结果仅存 `backtest_runs`（模拟），**不写 `ledger_transactions`、不接入券商交易**；结果标注"历史模拟，不构成投资建议"。
- API：`GET /api/v1/backtest/strategies`、`POST/GET /api/v1/backtest/runs`、`GET /api/v1/backtest/runs/{run_id}`；MCP 只读新增 `get_backtest_runs`。前端页面 `/backtest`（原生 SVG 净值曲线）。




- 前端页面：`/portfolio`（持仓与账本）。

## 12. Phase H 回测拟真度增强（本地模拟）

- 迁移增加到 `0007_backtest_realism`；CI 的 `downgrade -1` 覆盖 `0007↔0006`。
- A 股规则（T+1、涨跌停、停牌跳过）、完整费用模型（最低佣金、卖出印花税、双向过户费、滑点）、基准对比（`benchmark_security_id`）与 IS/OOS 切分（`split_date` / `in_sample_ratio`）均可经 `POST /api/v1/backtest/runs` 可选参数启用，默认向后兼容。
- 被拦截信号与费用拆解随 `backtest_runs` 持久化；结果仍为历史模拟，不写 `ledger_transactions`、不接券商。




## 13. Phase J 板块规则与参数网格（本地模拟）

- 板块涨跌停自动识别（`app/domain/market_rules.py`）：主板 ±10%、科创/创业板 ±20%、北交所 ±30%、指数/未知回退默认；`market_rules` 快照返回 `board_type` 与生效阈值；显式 `limit_up_pct`/`limit_down_pct` 始终可覆盖。
- 参数网格：`POST /api/v1/backtest/grid-search`（只读计算，`persist` 可选落库）；白名单策略、单次最多 25 组、必须提供 `split_date`/`in_sample_ratio`、严格按样本内总收益排序并标注 `oos_degradation`（IS−OOS）。
- 前端 `/backtest` 新增「参数网格扫描」区（IS/OOS 对比表 + 一键回填参数）与「自动识别板块涨跌停」开关；仍不写 `ledger_transactions`、不接券商。



## 14. Phase K AKShare 合规启用与每日行情同步（个人研究/非商用）

- 迁移增加到 `0008_market_sync_runs`（`market_sync_runs` 同步审计表，关联 `job_runs`）；CI 的 `downgrade -1` 覆盖 `0008↔0007`。
- 双开关默认关闭：构建参数 `INSTALL_AKSHARE=true` 才安装可选依赖；运行时 `MARKET_DATA_PROVIDER=akshare` 且 `AKSHARE_SYNC_ENABLED=true` 才注册定时同步（默认 `30 16 * * 1-5` Asia/Shanghai，需 `SCHEDULER_ENABLED=true`）。
- 同步范围：默认为**自选股中的股票 + `AKSHARE_SYNC_INDICES` 配置指数**，增量回看 3 天重叠；写入 `raw_market_data`/`market_bars(source=akshare)`，与 Mock 冲突时仅标记 `is_conflict` 不覆盖；每标的错误隔离并审计 `market_sync_runs`。
- API：`GET /api/v1/system/data-source`、`POST /api/v1/system/sync-now`（Mock/不可用/冷却/并发重复返回结构化错误）；前端顶栏徽章（`Mock 离线数据` / `AKShare 实盘研究`）与总览/回测/系统页横幅、「立即同步」（loading/冷却倒计时/部分失败告警）。
- 仍不写 `ledger_transactions`、不接券商；`pytest` 与 CI 全部使用离线 fixture，不调用真实 AKShare。完整启用步骤见 `docs/data-sources.md` §6。

