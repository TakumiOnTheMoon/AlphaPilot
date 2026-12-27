# F21 交付报告 — 市场状态分析与自适应降仓对比 API

> 规范：`AGENTS.md` §6.1；Commit `feat(F21): add market regime analysis and defensive sizing API`。
> 基线：`f93650f`（A13）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- `POST /api/v1/research/regime/analyze`（`require_auth`）：基于多资产等权基准与 A13 检测器输出 `segments[]`、`current_regime`、`counts`、`attribution_by_regime`（4 状态收益/夏普/回撤）；`high_vol_cash_ratio`（默认 `0.5`）将高波状态仓位换为现金，输出 `defensive_comparison`（原始 vs 降仓净值曲线与最大回撤改善）。
- 样本不足以检测状态时优雅返回 `has_regime: false` 与原因；接入 `no-store` 与 auth coverage。
- 单测 `backend/tests/test_regime_analyze_api.py`：4 状态归因、区间压缩、高波降仓回撤不劣化、样本不足降级。
