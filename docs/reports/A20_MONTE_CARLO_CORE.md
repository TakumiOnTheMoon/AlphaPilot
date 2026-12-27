# A20 交付报告 — 纯 Python 蒙特卡洛模拟引擎

> 规范：`AGENTS.md` §6.1；Commit `refactor(A20): add pure-Python Monte Carlo simulation and CVaR engine`。
> 基线：`d4b34eb`（U19）；纯标准库 `random`/`math`/`statistics`，固定 seed 可复现，零 DB/IO。

## 完成内容

- `backend/app/domain/monte_carlo.py::run_portfolio_monte_carlo`：支持 `bootstrap`（历史有放回重采样保留肥尾）与 `normal`（参数正态）两种无依赖采样；`random.Random(seed)` 确定性生成路径。
- 输出 `p10/p25/p50/p75/p90_curve` 分位路径锥；尾部指标 `var_95`、`cvar_95`（`CVaR >= VaR`）、`prob_loss`、`prob_drawdown_10`、`prob_drawdown_20`、`median_terminal_return`；可选 `sample_paths`（最多 20 条）。
- 单测 `backend/tests/test_monte_carlo.py`：固定种子可复现、分位单调序、CVaR >= VaR、极端负收益分布与非法参数校验。
