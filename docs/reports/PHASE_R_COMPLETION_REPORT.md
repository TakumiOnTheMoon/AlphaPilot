# Phase R 完成报告（多因子横截面评分 + 滚动回测与再平衡 + 持仓相关性矩阵）

- **日期**：2026-12-24
- **授权**：Phase R（多因子横截面评分与筛选方案持久化、组合再平衡与回测诊断、组合/自选相关性矩阵与数据健康度升级）。
- **状态**：Stage 1 → Stage 4 全部完成，本地质量门禁全部通过；**仅本地 commit，未 push、未打 `deploy-v0.9.0` tag、未部署**（等待用户验收）。
- **迁移**：新增 `0015_screener_presets`（`screener_presets` 表）；head = `0015_screener_presets`；`0015↔0014` 升降级往返通过。
- **红线遵守**：不改动登录/认证/OIDC 模块；`AUTH_REQUIRED` 默认仍为 `false`；CI/测试锁死 `MockMarketDataProvider`，无外网请求、无 skipped；无 `eval`/`exec`；未修改 `docs/decisions/` 历史 ADR；未把真实 `.env`/密钥入库；`ledger_transactions` 只读、只增/冲正；不接任何券商下单/查询接口。

## 1. Stage 1：多因子横截面评分与筛选方案持久化

### 后端
- 新增纯函数 `backend/app/domain/factor_score.py`（DB-free、确定性）：
  - 四维因子：`momentum`（20/60 日收益率）、`trend`（收盘相对 MA20/MA60 偏离度）、`volume`（5 日均量 / 20 日均量）、`low_volatility`（20 日年化波动率反向打分）。
  - 横截面 0~100 分位排名（并列取平均秩）；缺失/非有限值统一中性 50 分且不抛错。
  - 权重校验（未知字段/非数字/负数/总和 ≤0 抛 `ValueError`；允许缺省字段补 0）并自动归一化；输出总分、四项分项分、原始因子值与排名。
- 新增迁移 `backend/alembic/versions/0015_screener_presets.py` + `ScreenerPreset` 模型（`backend/app/db/models.py`、`app/db/__init__.py`）：
  - 表 `screener_presets(id, name, filters_json, weights_json, created_at, updated_at)`，`name` 唯一；`0015↔0014` 可升降级。
- API（`backend/app/api/screener.py`）：
  - 共享候选收集 `_collect_candidates`（保持既有 `GET /market/screener` 行为不变，新增 `_recent_series` 同时取收盘/成交量）。
  - **`POST /api/v1/market/screener/score`**（公开只读）：传入筛选条件 + `weights` + 分页，返回带 `factor_scores`、`factor_raw`、`total_score`、`rank` 的排序结果与归一化权重；非法权重 422 `validation_error`；不写账本。
  - 筛选方案（全部 `require_auth`）：`GET /api/v1/market/screener/presets`、`POST /api/v1/market/screener/presets`（严格白名单校验 `filters_json`、权重归一化保存、重名 409 `duplicate_preset`）、`DELETE /api/v1/market/screener/presets/{preset_id}`（404/删除配置）。
- 测试：`backend/tests/test_factor_score.py`（8 项 DB-free）；`backend/tests/test_pg_phase_r.py::test_migration_0015_roundtrip`、`test_screener_factor_score_and_presets_api`。

### 前端
- `frontend/src/lib/api.ts`：新增 `FactorWeights`/`ScreenerScore*`/`ScreenerPreset*` 类型与 `fetchScreenerScore`、`fetchScreenerPresets`、`createScreenerPreset`、`deleteScreenerPreset`。
- `frontend/src/app/screener/page.tsx`：
  - 新增「多因子权重」滑块面板（动量/趋势/量能/低波，0~100，自动归一化提示；总和 ≤0 前端拦截）；
  - 结果表「综合评分」徽章 + 分项得分/原始因子悬浮提示（`title` + hover/focus 浮层，含排名）；
  - 新增「筛选方案」下拉加载、名称保存、删除按钮（未登录且 `AUTH_REQUIRED=true` 时提示登录）；
  - 初始加载与筛选提交改走 `POST /market/screener/score`。
- 测试：`frontend/src/test/screener.test.tsx` 扩展为 10 项（权重提交/总和拦截/评分徽章与悬浮分项/保存/加载/删除/游客拦截）。

## 2. Stage 2：组合定期再平衡 + 回测收益分布与滚动指标

### 后端
- `backend/app/domain/backtest.py` 扩展（默认 `rebalance_freq="none"`，完全保持既有独立子回测行为）：
  - 新增 `RebalanceFreq` 白名单 `none/monthly/quarterly`；非法值抛 `ValueError`。
  - `run_portfolio_backtest(..., rebalance_freq=...)`：`monthly/quarterly` 走统一组合模拟 `_run_rebalanced_portfolio`：
    - 交易日并集上按周期末（月末/季末）收盘产生信号，下一交易日（T+1）开盘执行，防未来函数；
    - 按策略信号筛选 active 标的，active 内按配置权重（默认等权）计算目标金额与整手目标股数；先卖后买，按目标等权差额调仓；
    - 严格执行 T+1、涨跌停（含 ST ±5% 自动识别）、停牌跳过（`SUSPENDED_SKIPPED`）、现金不足（`INSUFFICIENT_CASH`）、最低佣金/印花税（卖出单边）/过户费/滑点；
    - 组合净值曲线按每日收盘市值 + 现金计算；各标的 `final_equity`/贡献度满足合计等于组合期末权益与总收益（四舍五入容差内）。
  - `PortfolioBacktestResult` 增加 `rebalance_freq`。
- 新增纯函数 `backend/app/domain/backtest_analytics.py`：
  - `compute_return_distribution`：日收益率直方图分桶（默认 10 桶）+ 均值、中位数、标准差、样本偏度、95% 日度 VaR（日收益 5% 分位，负值表示损失风险）；
  - `compute_rolling_metrics`：滚动 60 日年化夏普与年化波动率序列，数据不足（<60 个日收益）安全返回空数组；`risk_free_rate` 可配置；
  - `compute_top_drawdowns`：Top 3 回撤区间（峰值日、谷底日、深度、修复日/修复天数/是否修复；未修复按截至最新日期计）；
  - `build_backtest_analytics` 组合三个诊断；空/短曲线安全返回。
- API（`backend/app/api/backtest.py`、`backtest_schemas.py`）：
  - `POST /api/v1/backtest/portfolio-run` 支持 `rebalance_freq`（`none/monthly/quarterly`，非法 422），返回 `rebalance_freq` 与 `analytics`（只读不写库）；
  - 单标的 `POST /backtest/runs` 与既有 `GET /backtest/runs*` 响应新增 `analytics`（从存储的 `equity_curve` 即时计算，不改表结构、不落库）。
- 测试：`backend/tests/test_backtest_analytics.py`（5 项 DB-free）；`test_backtest_portfolio.py` 新增月度/季度再平衡、停牌跳过与非法频率用例；`test_pg_phase_r.py::test_backtest_analytics_and_portfolio_rebalance_api`。

### 前端
- `frontend/src/lib/api.ts`：新增 `RebalanceFreq`/`REBALANCE_FREQ_LABELS`、收益分布/滚动指标/回撤/`BacktestAnalytics` 类型，扩展单标的与组合响应/请求类型。
- 新增原生 SVG（零新增依赖）：
  - `frontend/src/components/ReturnDistributionChart.tsx`：日收益直方图柱状图 + 95% VaR 红色虚线标线 + 均值线 + 均值/中位数/偏度/波动摘要；
  - `frontend/src/components/TopDrawdownsTable.tsx`：Top 3 回撤区间明细（深度/峰值日/谷底日/修复日/修复天数/已修复状态）。
- `frontend/src/components/PortfolioBacktestPanel.tsx`：新增「再平衡频率」选择（不调仓/月度/季度）、响应头展示当前再平衡频率、结果区接入 `pf-analytics`（分布图、Top 3 回撤、最新滚动 60 日夏普/波动摘要）。
- `frontend/src/app/backtest/page.tsx`：单标的回测结果新增 `single-analytics` 诊断区（收益分布、Top 3 回撤、滚动摘要）。
- 测试：`frontend/src/test/backtest-analytics.test.tsx`（4 项组件用例）、`portfolio-backtest.test.tsx`（3 项，含再平衡参数提交与诊断渲染）、`backtest-page.test.tsx`（7 项，含单标的诊断区）。

## 3. Stage 3：组合与自选相关性矩阵 + 数据健康度升级

### 后端
- 新增纯函数 `backend/app/domain/correlation.py`：
  - `pearson_correlation`：等长序列 Pearson r；长度不一致/样本不足/方差为 0（零除）返回 `None`；
  - `compute_correlation_matrix`：2~15 只标的、窗口 2~500（前端提供 60/120/250），严格取各标的**共同有效交易日**（收盘有限且 >0）的最后 `window+1` 个交易日，计算 `window` 个日简单收益率；输出对称矩阵（对角线 1.0，无效为 `null`）、共同交易日数/有效收益样本数/起止日期、`insufficient_data`、高相关对（>0.7 降序）。
- 新增 API `backend/app/api/correlation.py`（`app/main.py` 注册）：
  - **`GET /api/v1/portfolio/correlation?account_id=<ledger_id>&window=60`**（`require_auth`）：从账本重放当前账户持仓标的；不足 2 只返回 200 + `insufficient_data=true` 空矩阵；超过 15 只返回 422；未知账户 404；
  - **`POST /api/v1/market/correlation`**（公开只读）：`{"symbols":[security_id...], "window":60}`，2~15 只，重复自动去重后校验；未知标的 404；
  - 两个端点均只读已入库行情，返回 `note` 免责声明，不联网、不写账本。
- 数据健康度升级（`backend/app/api/research.py`、`backend/app/api/schemas.py`）：
  - `GET /api/v1/data-health` 新增 `stock_count`、`trusted_bar_count`（adjust_type=none/非冲突/已披露/quality_status=ok）、`quality_ok_pct`、`analysis_ready_symbols`（≥61 条可信日线，供因子评分与相关性分析）、`latest_trade_date`。
- 测试：`backend/tests/test_correlation.py`（5 项 DB-free，含严格共同日期对齐、零方差、不足数据、校验与路由注册）；`test_pg_phase_r.py::test_correlation_portfolio_and_market_api`。

### 前端
- `frontend/src/lib/api.ts`：新增 `CorrelationWindow`/`CorrelationSymbol`/`CorrelationPair`/`CorrelationResponse` 与 `fetchPortfolioCorrelation`、`fetchMarketCorrelation`；扩展 `DataHealthResponse` 可选字段。
- 新增原生 SVG/组件（零新增依赖）：
  - `frontend/src/components/CorrelationMatrixChart.tsx`：红（正相关）/蓝（负相关）/灰（中性/无数据）对称热力矩阵，数值直显，SVG `<title>` 悬浮提示，`>0.7` 橙色描边高亮并在图例/高相关列表中展示；
  - `frontend/src/components/CorrelationCard.tsx`：60/120/250 日窗口切换、加载/错误重试/空态/数据不足提示、矩阵与共同交易日/区间元信息；
  - `/portfolio` 接入「持仓相关性矩阵」卡片（按当前账本账户请求 `GET /portfolio/correlation`，ALL 时按全部流水持仓），`/watchlist` 接入「自选股相关性矩阵」卡片（按自选列表请求 `POST /market/correlation`）；
  - `/system` 数据健康页新增「分析就绪度」卡片区（股票数、可信行情条数、质量通过率、可分析标的≥61 日、最新交易日）。
- 测试：`frontend/src/test/correlation.test.tsx`（6 项：矩阵对称/高亮/悬浮、组件空态、窗口切换、不足数据、自选页集成）；`provider-badge.test.tsx` 扩展分析就绪度断言；`portfolio.test.tsx` 既有用例保持通过。

## 4. Stage 4：本地质量门禁（实际执行）

| 检查 | 命令 / 范围 | 结果 |
|------|-------------|------|
| Ruff lint | `ruff check app tests` | All checks passed |
| Ruff format | `ruff format --check app tests` | 131 files already formatted |
| Mypy | `mypy app` | Success: no issues found in 81 source files |
| Alembic 全量往返 | 全新 PG16 临时 schema：`upgrade head → downgrade -1 → upgrade head` | head `0015_screener_presets`，`0015↔0014` 往返通过 |
| Alembic 离线 DDL | `alembic upgrade head --sql` | 成功，含 `0015_screener_presets` 建表（21 个 CREATE TABLE） |
| 后端测试 | `pytest -q`（全新 PG16 临时 schema，含全部 PG 集成） | **271 passed / 0 skipped / 48 文件** |
| 前端 typecheck | `npm run typecheck` | 通过 |
| 前端 Vitest | `npm run test` | **119 passed / 27 文件** |
| 前端 build | `npm run build` | 成功（13 路由，14 页面含 `_not-found`；含 `/screener`、`/backtest`、`/portfolio`、`/watchlist`、`/system`） |
| 后端全量 pytest 日志检查 | 计数进度点 + 检索 skipped/failed | 271 dots；无 `skipped`、无 failed/error |

> 本地 PG 说明：本机 PostgreSQL 用户无 `CREATE DATABASE` 权限，使用临时 schema + `DATABASE_URL` 连接参数 `options=-csearch_path=<schema>` 执行迁移与全量测试；测试后已删除临时 schema。CI 仍使用 `postgres:16-alpine` 的独立 `alphapilot` 数据库。

## 5. Git 提交（本地；未 push）

- `194b2b5` Stage R-1：`feat(phase-r): multi-factor screener scoring, presets (0015) and scoring UI`
- `af934e9` Stage R-2：`feat(phase-r): portfolio rebalancing and backtest diagnostics with SVG analytics`
- `89ae387` Stage R-3：`feat(phase-r): correlation matrix APIs, SVG heatmap and analysis readiness health`
- Stage R-4（本报告、`docs/HANDOFF_CONTEXT.md`、`AGENTS.md`、`docs/README.md`）包含在紧随其后的本地 docs 提交中。

## 6. 已知边界 / 风险

- 因子评分基于已入库**未复权日线**的横截面分位，仅研究辅助，不是收益预测或买卖建议；缺失因子按中性 50 分处理，数据不足时排序可能偏中性。
- 再平衡模式将策略信号应用于周期末收盘，在下一交易日开盘按 active 标的等权调仓；默认 `none` 保持原独立子回测口径不变。停牌/涨跌停/现金不足会被记录为 blocked 信号并跳过，不保证成交。
- 收益分布/滚动指标/Top 3 回撤由 `equity_curve` 即时计算；单标的 `analytics` 不落库（`backtest_runs` 仍只存原有字段），`rolling` 数据不足返回空数组；VaR 使用日收益 5% 分位估算，非参数法，未做分布假设或压力测试。
- 相关性矩阵严格取全部标的的共同有效交易日；若单个标的停牌/历史过短，会减少可用收益样本甚至返回 `insufficient_data=true`；相关系数仅描述历史线性关系，不代表未来或因果关系。
- 组合持仓相关性端点对 >15 只持仓返回 422（未自动截断）；`account_id` 与既有 `/portfolio/positions` 一致使用账本 `accounts.id`。
- Phase R 未触碰登录/认证/OIDC，`AUTH_REQUIRED` 默认 `false`；AKShare/外部数据源未新增默认启用项；未 push、未打 `deploy-v0.9.0` tag、未部署，线上仍为 `deploy-v0.8.0`（Phase Q，迁移 `0014`）。
- CI 尚未验证本次提交（未 push）；用户验收并 push 后需确认 PostgreSQL 16 下 `0015↔0014` 升降级、271 后端测试 0 skipped、119 前端测试与 build 全部通过。

## 7. 下一步建议

1. 等待用户验收 Phase R；确认后执行 `git push origin main`，观察 GitHub Actions `CI`（重点确认 271 backend passed / 0 skipped 与 `0015` 迁移往返、119 frontend passed 与 build）。
2. CI 全绿后打并推送 `deploy-v0.9.0` tag，确认 `Deploy (AlphaPilot)` 执行 `alembic upgrade head` 升至 `0015_screener_presets`、smoke test 与 PG 隔离校验成功。
3. 上线后核验：`/screener` 多因子权重/评分悬浮/方案保存加载删除；`/backtest` 单标的与组合回测诊断图/表与再平衡频率；`/portfolio` 与 `/watchlist` 相关性矩阵及 60/120/250 切换；`/system` 分析就绪度卡片。
4. 可选后续（需用户确认）：将因子评分结果接入选股器一键回测/自选；增加更多回测策略；为单标的 `analytics` 选择持久化方案；统一认证/OIDC 就绪后替换本地登录（Phase R 明确未改动）。

