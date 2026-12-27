# F17 交付报告 — 多资产滚动样本外（Walk-Forward）优化验证

> 规范：`AGENTS.md` §6.1；Commit `feat(F17): add multi-asset rolling walk-forward out-of-sample optimizer API`。
> 基线：`4eeeb51`（F16）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 滚动 Walk-Forward 引擎 `domain/portfolio_backtest.py::run_portfolio_walk_forward`
- 按 `train_days`（默认 90，30~500）与 `test_days`（默认 30，10~250）切分不重叠的 `(train_slice, test_slice)` 折；仅用 `train_slice` 收益经 A11 求解目标权重，严禁接触 `test_slice`。
- 测试折首日按上一折漂移权重与目标权重之差扣除切换换手成本，随后自然漂移；拼接全部折得到 `oos_dates`、`oos_curve`、`oos_benchmark_curve`（等权同成本）及 `oos_metrics`/`oos_benchmark_metrics`。
- `folds[]` 输出 `fold_index`、`train_range`、`test_range`、`weights`、`oos_return`、`benchmark_return`、`excess_return`、`oos_sharpe`、`oos_max_drawdown`、`weight_turnover_from_prev`。
- `stability`：`win_rate_vs_benchmark`、`avg_fold_turnover`、`weight_std_by_asset`。
- 不足以切出 ≥ 2 折时优雅返回 `has_walk_forward: false` 与最小交易日说明，不抛 500。

### 2. API 与测试
- `POST /api/v1/portfolio/walk-forward`（`require_auth`，接入 `batch_guards` 2~20）。
- `backend/tests/test_portfolio_walk_forward.py`：折切分无重叠、无未来函数（改动未来价格不影响首折权重）、切换成本单调性、样本不足降级、API 与 auth coverage。
