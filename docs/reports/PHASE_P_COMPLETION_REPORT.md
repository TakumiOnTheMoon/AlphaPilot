# Phase P 完成报告（策略工作台串联 + 组合风险体检/月度热力图 + 账本对账 + 研究笔记联动）

- **日期**：2026-12-24
- **授权**：Phase P（选股器↔自选↔回测全链路打通、策略预设保存复用、组合风险体检与月度收益热力图、持仓快照对账、AI 研究笔记与标的/回测联动）。
- **状态**：**已实现并通过本地质量门禁**；按用户要求**只做本地 commit，未 push、未打 `deploy-v0.7.0` tag、不部署**。
- **迁移**：新增 `0012_strategy_presets`（`strategy_presets` 表；严格支持 `0012↔0011` 升降级，`alembic upgrade 0011:0012 --sql` 已核对 DDL）。
- **红线延续**：`AUTH_REQUIRED` 默认 false；CI/`pytest -q` 锁死 `MockMarketDataProvider`、零外网请求、无 skipped；无 `eval`/`exec`；不修改 `docs/decisions/`；不提交真实 `.env`/密钥；不接券商接口；`ledger_transactions` 只增/冲正（对账只读）。

## 1. Stage P-1：组合风险体检与月度收益热力图

- **领域纯函数** `backend/app/domain/portfolio_risk.py`：
  - `compute_monthly_returns(equity_series, invested_cost=...)`：按年×月聚合的组合权益月度环比收益率（首月锚定累计投入成本；无锚点时以首月末值为基）；
  - `compute_concentration(positions)` → `ConcentrationResult`：前 1/3/5 大持仓占比 **CR1/CR3/CR5**、**HHI 赫芬达尔指数**（权重平方和，1 = 单一持仓）、Top 持仓排序；
  - `compute_drawdown(equity_series)` → `DrawdownInfo`：**当前回撤**、**历史最大回撤**、峰值/谷底日期、**修复天数**（未修复则给出已过天数）；
  - `build_risk_hints(...)`：**纯规则阈值风险提示**（单一持仓 > 35%、前三大 > 70%、现金占比 < 5% / > 60%、最大回撤 > 15%、ST 持仓暴露），措辞明确声明「仅供参考、不构成投资建议」，不含买入/卖出字样；
  - `compute_portfolio_risk(...)` 组装 `PortfolioRiskResult`（现金占比、投入占比等）。
- **API**：`GET /api/v1/portfolio/risk-report`（`require_auth`；支持 `account_id`；404 账号不存在、422 账本无效）。
- **前端**：
  - 新增原生 SVG `frontend/src/components/MonthlyReturnHeatmap.tsx`（年×月收益热力图：红涨绿跌色阶、深浅表示幅度、`<title>` 悬浮提示显示期初/期末权益；`returnColorClass`/`returnIntensity` 工具函数）；
  - 新增 `frontend/src/components/PortfolioRiskCard.tsx`（CR1/CR3/CR5/HHI、当前/最大回撤、修复天数、风险提示徽章 + Top 持仓 + 内嵌热力图）；
  - `/portfolio` 集成风险体检卡片。
- **测试**：`backend/tests/test_portfolio_risk.py`（9 项 DB-free 单测：集中度/HHI、回撤与修复、月度收益锚定、风险提示、路由注册）；`tests/test_pg_phase_p.py`（`test_portfolio_risk_report_api`）；`frontend/src/test/portfolio-risk.test.tsx`（5 项）+ `portfolio.test.tsx` 新增风险卡用例。

## 2. Stage P-2：选股器 ↔ 自选股 ↔ 回测全链路打通 + 策略预设

### 2.1 选股器批量操作与深链
- `/screener` 结果表新增多选勾选列（`2~10` 只），顶部「已选 N/10」选择条 + **「一键带入多标的组合回测」**（`/backtest?mode=portfolio&symbols=1,2`）+ 清除选择；
- 单行新增 **「一键回测」**（`/backtest?symbol=<id>`）、**「新建告警」**（`/alerts?symbol=<id>`）、**「相关笔记」**（`/securities/<id>#research-notes`）；
- `/backtest` 读取 URL query 自动预填：`mode=portfolio` 切到组合 Tab 并以 `symbols` 预选（`PortfolioBacktestPanel` 新增 `initialSelected` prop）；`symbol` 预填单标的表单；
- `/alerts` 读取 `?symbol=` 预填规则表单 `security_id`。

### 2.2 策略模板保存与复用
- **迁移** `backend/alembic/versions/0012_strategy_presets.py`（`strategy_presets`：`id`/`name`/`mode`/`strategy_type`/`params_json`(JSONB)/`symbols_json`(JSONB)/`created_at`/`updated_at`，唯一约束 `uq_strategy_presets_name_mode`，索引 `mode`）；
- **模型** `StrategyPreset`（`app/db/models.py`）；
- **Schema** `StrategyPresetCreate`（校验 `mode∈{single,portfolio}`、组合须 2~10 个不重复标的、单标的至多 1 个）/ `StrategyPresetOut`；
- **API**（读写均 `require_auth`）：`GET /api/v1/backtest/presets?mode=`、`POST /api/v1/backtest/presets`（`validate_backtest_params` 白名单校验 → 422；重名同模式 409；未知标的 404）、`DELETE /api/v1/backtest/presets/{id}`（404）；
- **前端** `/backtest`：新增「策略预设」面板 —— 下拉加载已存预设、**「加载预设」**（回填策略/参数/标的）、**「保存当前参数为预设」**、删除。
- **测试**：`backend/tests/test_strategy_presets.py`（6 项）；`tests/test_pg_phase_p.py`（`test_migration_0012_roundtrip`、`test_strategy_presets_api_flow`）；前端 `backtest-page.test.tsx`（预设保存/加载、URL 预填 2 项）、`screener.test.tsx`（多选/深链）、`alerts-page.test.tsx`（`?symbol=` 预填）。

## 3. Stage P-3：账本对账与研究笔记联动

### 3.1 持仓快照对账单
- **领域纯函数** `backend/app/domain/reconciliation.py`：校验账本会计恒等式
  `已实现盈亏 + 分红 + 未实现盈亏 == 现金(cash_flow) + 持仓市值`（买入费用已含于成本法，仅作展示）；
  `difference = 左侧 - 右侧`，`|difference| ≤ tolerance(默认 0.01)` 判定 `is_balanced`；未估值持仓按成本计入并列入 `unvalued_positions`。
- **API**：`GET /api/v1/portfolio/reconciliation-report`（`require_auth`；支持 `account_id`、`as_of`（按日期截断账本事实 + 点位估值）；返回期初/期末、现金、市值、已实现/未实现、分红、费用、`left_side`/`right_side`/`difference`/`tolerance`/`is_balanced`、持仓明细）。
- **前端**：新增 `frontend/src/components/ReconciliationCard.tsx`（「✅ 已平账 / ⚠️ 存在差额」徽章、差额与容差、左右侧明细、**一键导出 CSV/JSON**（`buildReconciliationCsv` 纯函数）、展开持仓明细）；`/portfolio` 集成。

### 3.2 研究笔记与标的/回测联动
- **API**：`GET /api/v1/ai/notes` 新增 `symbol` 查询参数（按代码/名称模糊筛选，与既有 `security_id` 并存）。
- **前端**：
  - 新增 `frontend/src/components/ResearchNotesPanel.tsx`（按 `security_id` 列出相关研究笔记：provider/model、来源徽章、摘要、证据/结论条数；锚点 `id="research-notes"`），集成到个股详情页 `securities/[securityId]`；
  - 选股器行内「相关笔记」直链到详情页锚点；
  - 回测结果页新增 **「沉淀为研究笔记」**：把本次回测策略/参数/区间/总收益/年化/最大回撤/夏普/卡玛/胜率/交易次数拼成结构化 Markdown 草稿，可一键复制或关闭（仅草稿，不直接写库）。
- **测试**：`backend/tests/test_reconciliation.py`（4 项）；`tests/test_pg_phase_p.py`（`test_reconciliation_report_api_and_ai_notes_symbol_filter`）；前端 `reconciliation.test.tsx`（CSV 构建、已平账/差额徽章、未估值提示、研究笔记面板空态/列表）、`backtest-page.test.tsx`（笔记草稿）。

## 4. 质量门禁（本地）

- 后端：`ruff check app tests` All checks passed；`ruff format --check app tests` 113 files；`mypy app` 71 source files / 0 error；`alembic heads` = `0012_strategy_presets`，`alembic upgrade 0011_auth_mfa_passkeys:0012_strategy_presets --sql` DDL 正确；`pytest -m 'not integration'` **175 passed**（`52 deselected` 为需 PostgreSQL 的集成用例，将在 CI 执行）。
- 前端：`npm run typecheck` 通过；`npm run test` **23 文件 / 95 passed**；`npm run build` 成功（12 路由）。
- 待 CI 验证：`tests/test_pg_phase_p.py` 全部用例（`0012↔0011` 升降级往返、预设 API 流、对账 API + `as_of`、`ai/notes?symbol=`）。

## 5. Git 提交（本地，未 push）

- `fc42e8b` feat(phase-p): portfolio risk report (monthly heatmap, concentration, drawdown) + risk card
- `9d6f108` feat(phase-p): screener->backtest/alerts deep links + strategy presets (migration 0012)
- `32ac361` feat(phase-p): reconciliation report + research notes symbol filter, notes panel and backtest note draft
- 本报告及文档更新见后续 docs commit。

## 6. 已知边界

- 风险提示均为阈值规则观察，非投资建议；月度收益以派生权益序列按月环比计算（首月以累计投入成本为锚），受 Mock/已入库行情与账本重放口径影响。
- 对账恒等式不含现金存取（账本无独立「存入/取出」流水类型；现金 = 累计现金流 `cash_flow`）。
- 选股器深链的多标的预选通过 URL query 传入（≤10 个），刷新页面仍保留。
- 研究笔记「沉淀」仅生成可复制草稿，不写入 `ai_research_notes` 表（写入仍通过既有 `POST /api/v1/ai/brief`）。
- 未 push、未打 `deploy-v0.7.0`（按用户要求本地提交）。
