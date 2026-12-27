# F16 交付报告 — 多资产周期性漂移再平衡回测引擎

> 规范：`AGENTS.md` §6.1；Commit `feat(F16): add multi-asset drift-and-rebalance backtest engine and API`。
> 基线：`48a2856`（A11）；无新增迁移（head 仍 `0022_request_metrics_and_alerts`）。

## 完成内容

### 1. 纯函数引擎 `domain/portfolio_backtest.py`
- `run_portfolio_rebalance_backtest()`：支持 `daily` / `weekly` / `monthly` / `quarterly` / `buy_and_hold` 与 `equal_weight` / `inverse_vol` / `min_variance` / `custom_weights`。
- **严防未来函数**：调仓日 `t` 仅使用 `returns[max(1, t-lookback_days) : t]` 求解目标权重；当日收益先使持仓自然漂移，再按 `turnover = 0.5 Σ|w_target - w_drift|` 与 `turnover * 2 * (fee_bps + slippage_bps) / 10000` 扣减摩擦成本。
- 输出 `portfolio_curve`、`benchmark_equal_weight_curve`（同成本口径）、`asset_curves`、复用 `A08::compute_equity_metrics` 的 `metrics`/`benchmark_metrics`/`excess_return`、`extract_drawdown_periods(top_n=3)`、换手率/总成本统计及最近 60 条 `rebalance_events`。

### 2. API `POST /api/v1/portfolio/backtest`（`require_auth`）
- 新模块 `backend/app/api/portfolio_studio.py`（不触碰既有账本 API `api/portfolio.py`）；`load_aligned_data` 复用 `_trusted_analytics_bars` 求共同交易日，接入 `batch_guards`（2~20 标的），共同日 `< 20` 返回 422 `insufficient_common_days`，`custom_weights` 缺失/全零返回 422。

### 3. 测试与验证
- `backend/tests/test_portfolio_backtest.py`：无成本 `buy_and_hold` 恒等校验、未来价格改动不影响当期目标权重、手续费/滑点单调递减、周/月/季调仓识别、共同日不足 422、auth coverage。
