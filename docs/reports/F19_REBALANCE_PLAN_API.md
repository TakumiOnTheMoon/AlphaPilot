# F19 交付报告 — 调仓计划 API

> 规范：`AGENTS.md` §6.1；Commit `feat(F19): add portfolio rebalance trade plan API`。
> 基线：`686d972`（A12）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- `POST /api/v1/portfolio/rebalance/plan`（`require_auth`）：接受 `positions[]`（symbol + shares）、`cash_balance`、`target_weights` 或 `allocation_method`（调用 A11 实时求解）、`drift_threshold`/`min_trade_amount`/`lot_size`/`fee_bps`/`slippage_bps`。
- 最新可信收盘价取自 `load_aligned_data`，复用 `A12::build_rebalance_plan` 输出 `orders[]` 与 `summary`；`include_risk_comparison=true` 时复用 A11 收缩协方差对比调仓前后年化波动率。
- 接入 `no-store` 缓存策略与 auth coverage；测试 `backend/tests/test_rebalance_plan_api.py` 覆盖正常调仓、实时求解权重、负权重 422 与现金安全。
