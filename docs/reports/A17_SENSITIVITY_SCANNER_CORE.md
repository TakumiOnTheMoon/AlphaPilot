# A17 交付报告 — 纯 Python 二维参数高原扫描器

> 规范：`AGENTS.md` §6.1；Commit `refactor(A17): add pure-Python 2D parameter sensitivity scanner`。
> 基线：`4412185`（U16）；零 DB/IO，复用 `F16::run_portfolio_rebalance_backtest`。

## 完成内容

- `backend/app/domain/sensitivity_scanner.py`：
  - `scan_parameter_grid(dates, prices_by_symbol, x_param, x_values, y_param, y_values, base_config)`：支持 `lookback_days` / `rebalance_freq` / `max_weight` / `allocation_method` 二维组合，输出 `sharpe_matrix`、`return_matrix`、`drawdown_matrix`、`cells[]`、`best_cell`（最高夏普）与 `most_robust_cell`（最稳健高原中心）；上限 36 格、共同日 ≥20、标的 2~20。
  - `robustness_score`：8 邻域均值减去离散度，惩罚孤立尖峰、奖励高原中心。
- 单测 `backend/tests/test_sensitivity_scanner.py`：高原中心优于孤立尖峰、矩阵维度对齐、非法参数与超限边界。
