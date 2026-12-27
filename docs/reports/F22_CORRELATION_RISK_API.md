# F22 交付报告 — 相关性矩阵与风险预算 API

> 规范：`AGENTS.md` §6.1；Commit `feat(F22): add cross-asset correlation matrix and risk parity API`。
> 基线：`a0b7122`（A14）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- `POST /api/v1/portfolio/correlation-risk`（`require_auth`）：支持 `window`（30/60/120/250）与 `allocation_method`（含新增 `erc`），输出 `correlation_matrix`、`weights`、`risk_contributions[]`（资金权重 vs 风险占比/MRC/RC）、`portfolio_volatility`（年化 %）与 `diversification_ratio`。
- 接入 `no-store` 与 auth coverage；单测 `backend/tests/test_correlation_risk_api.py` 覆盖 ERC 风险占比守恒、相关性维度、非法窗口 422。
