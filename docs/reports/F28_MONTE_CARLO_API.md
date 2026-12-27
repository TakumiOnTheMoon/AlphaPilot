# F28 交付报告 — 蒙特卡洛尾部风险 API

> 规范：`AGENTS.md` §6.1；Commit `feat(F28): add portfolio Monte Carlo fan chart and CVaR API`。
> 基线：`1015014`（A20）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

- `POST /api/v1/portfolio/monte-carlo`（`require_auth` + `no-store`）：基于组合历史回测净值收益率调用 A20 引擎；`batch_guards` 严格限制 `num_paths <= 1000`、`horizon_days <= 252`；固定 `seed` 可复现，支持 `bootstrap`/`normal`。
- 返回完整分位锥（`p10/p25/p50/p75/p90_curve`）、最多 20 条代表性样本路径与尾部风险摘要（`var_95`、`cvar_95`、`prob_loss`、`prob_drawdown_10/20`）。
- 单测 `backend/tests/test_monte_carlo_api.py` + auth coverage：分位维度、样本路径上限、固定种子复现、路径数超限 422。
