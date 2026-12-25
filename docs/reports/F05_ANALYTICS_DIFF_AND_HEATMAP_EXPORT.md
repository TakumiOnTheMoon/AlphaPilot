# F05 交付报告 — 单标的 Analytics 快照 Diff 对比 & 参数敏感性热力图导出

> 规范：`AGENTS.md` §6.1；Commit `feat(F05): add symbol analytics snapshot diff API and heatmap CSV export`。
> 基线：`a64043e`；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 快照变化对比 API
- `backend/app/domain/analytics.py`：`compute_snapshot_diff(before, after)` 纯函数计算 `trend_score`/`sharpe`/`annualized_volatility`/`max_drawdown`/`beta`/`rsi` 逐项 `after - before`，任一侧为 `None` 或非数值时安全返回 `None`。
- `backend/app/api/research.py` + `schemas.py`：`GET /api/v1/research/{symbol}/analytics/diff`（`require_auth`），可选 `from_date`/`to_date`，默认最近两条快照；不足 2 条返回 `has_diff=false` 空状态，绝不 500。
- `components/SymbolAnalyticsCard.tsx` 底部新增「较上期变化」胶囊条（趋势/夏普/波动率/回撤/Beta，正负低饱和度语义色，无上期时隐藏）。
- `lib/api.ts` 新增 `fetchAnalyticsSnapshotDiff`。

### 2. 参数热力图 CSV 导出
- `backend/app/api/backtest.py`：`POST /api/v1/backtest/heatmap/export.csv`（`require_auth`），复用 `param_heatmap` 计算并拍平为 `param_x,param_y,sharpe,total_return,max_drawdown`，统一走 `safe_csv_response`（UTF-8 BOM + 公式注入防护）。
- `components/ParameterHeatmapPanel.tsx` 新增「导出网格 CSV」按钮与 loading 禁用文案；`lib/api.ts` 新增 `exportHeatmapCsv`。

### 3. 测试与验证
- `backend/tests/test_analytics_diff_heatmap.py`（纯函数 Diff、API 正常/单侧 None/不足 2 条、热力图 CSV 格式）。
- `frontend/src/test/analytics_diff_heatmap.test.tsx`（较上期变化胶囊条、网格 CSV 导出）。
- 相关 2 文件 4 项前端测试通过；ruff/format/mypy 通过。

## 影响与边界
- 默认基线不变；Diff 仅基于已持久化快照；未触碰 `ledger_transactions`。
