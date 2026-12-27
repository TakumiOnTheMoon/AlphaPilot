# F27 交付报告 — Black-Litterman 观点融合 API

> 规范：`AGENTS.md` §6.1；Commit `feat(F27): add Black-Litterman view blending API`。
> 基线：`fb47188`（A19）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- `POST /api/v1/portfolio/black-litterman`（`require_auth` + `no-store`）：入参 `symbols[]`（2~20）、时间区间、`prior_method`（`equal_weight`/`inverse_vol`/`erc`）、`risk_aversion`、`tau`、`views[]`（最多 10 条，`absolute`/`relative` + 置信度）、`max_weight`。
- 基于可信日线年化协方差与先验均衡收益计算后验，返回 `implied_returns`、`posterior_returns`、`prior_weights`、`posterior_weights`、`weight_deltas`、`expected_return`、`expected_volatility`。
- 接入 `batch_guards` 观点上限与 auth coverage；单测 `backend/tests/test_black_litterman_api.py` 覆盖无观点退化、绝对/相对观点拉动与非法观点 422。
