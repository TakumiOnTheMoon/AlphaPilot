# F02 交付报告 — 跨标的 Analytics 横向评分榜 & 组合微调 CSV 导出

> 规范：`AGENTS.md` §6.1；Commit `feat(F02): add analytics leaderboard endpoint and portfolio mix CSV export`。
> 基线：`17b4759`；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 跨标的 Analytics 评分榜
- `backend/app/api/research.py` + `schemas.py`：新增 `GET /api/v1/research/analytics/leaderboard`（`require_auth`）：
  - 以 `symbol_analytics_snapshots` 每只标的最新 `as_of_date` 快照聚合（`MAX(as_of_date)` 分组 + `tuple_.in_`）；
  - 支持 `sort_by`（`trend_score`/`sharpe`/`annualized_volatility`/`max_drawdown`/`beta`）、`order`（`asc`/`desc`）、`tag`（可选自选股标签过滤）、`limit`（默认 50，上限 200）；
  - 空库或无匹配标签返回空列表，不抛错；无效 `sort_by` 返回 `422`。
- 前端 `components/AnalyticsLeaderboard.tsx` 挂载 `/diagnostics`：排序切换、升降序、标签过滤、标的行点击直跳 `/securities/[securityId]`。

### 2. 组合微调报告 CSV 导出
- `backend/app/api/backtest.py`：新增 `POST /api/v1/backtest/portfolio-mix/export.csv`（`require_auth`），复用 `portfolio_mix` 计算逻辑，导出 `section,key,value,detail` 结构（权重配置 + 组合核心指标 + 相关性矩阵），UTF-8 BOM + `render_csv` 公式注入防护。
- `components/StrategyMixPanel.tsx`：新增「导出组合报告 CSV」按钮与导出提示。
- `lib/api.ts`：新增排行榜与 CSV 导出客户端类型/函数。

### 3. 测试与验证
- `backend/tests/test_analytics_leaderboard.py`（空库、排序、标签过滤、`require_auth`、CSV 格式与 BOM）。
- `frontend/src/test/analytics-leaderboard.test.tsx`（空态、榜单与跳转链接、升降序、组合报告 CSV 导出）。
- 局部门禁（全新 PG17 临时 schema）：ruff/format/mypy 通过；3 项后端 + 2 项前端测试通过。

## 影响与边界
- 默认基线不变；未触碰 `ledger_transactions`；无新迁移与重依赖。
- 排行榜仅基于已持久化快照（未生成快照的标的不会出现在榜单）。
