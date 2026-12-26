# F12 交付报告 — 组合风险归因与回撤期诊断

> 规范：`AGENTS.md` §6.1；Commit `feat(F12): add portfolio risk attribution, monthly returns and drawdown API`。
> 基线：`36d510c`（F11）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 纯函数计算层 `domain/risk_attribution.py`
- `build_monthly_returns(dates, curve)`：按月末净值计算月度收益，输出 `year` × `month` 矩阵（缺失月份安全为 `None`）与明细项。
- `compute_strategy_contributions(strategy_curves, normalized_weights)`：按 `权重 × 子策略收益` 计算加权贡献度；因各策略同初始资金且线性加权，贡献度加总与组合总收益一致（容差内）。
- `compute_risk_attribution()`：复用 `A08::extract_drawdown_periods` 输出 Top 3 回撤区间、月度收益矩阵与贡献度。

### 2. 后端接口
- `POST /api/v1/backtest/blend-strategies/attribution`（`require_auth`）：复用 `BlendStrategiesRequest` 与 `run_strategy_blend`，通过 `batch_guards` 限制权重策略数与日期跨度（≤2000 天），返回 `top_drawdowns`、`monthly`、`contributions`、`blended_total_return_pct`、`total_contribution_pct`。

### 3. 测试与验证
- `backend/tests/test_risk_attribution.py`：月度收益对齐与缺失月份、贡献度加总一致性、Top 3 回撤、API 200/422；auth coverage 新增 401 断言。
