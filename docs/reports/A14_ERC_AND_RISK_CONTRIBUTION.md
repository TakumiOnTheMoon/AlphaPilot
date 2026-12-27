# A14 交付报告 — ERC 风险平价求解器与相关性/风险贡献拆解

> 规范：`AGENTS.md` §6.1；Commit `refactor(A14): add ERC risk parity solver and correlation/MRC helpers`。
> 基线：`a5c0e76`（U13）；纯标准库扩展 `domain/portfolio_optimizer.py`。

## 完成内容

- `compute_correlation_matrix(returns_matrix)`：N×N 对称 Pearson 相关矩阵，对角线 `1.0`，零方差安全置 `0.0`，结果裁剪至 `[-1, 1]`。
- `equal_risk_contribution(symbols, cov_matrix, max_iter=500, tol=1e-7)`：确定性乘法迭代 $w_i \propto 1/(\Sigma w)_i$ 求解真实风险平价，非负、和为 `1.0`；零方差标的自动排除并分配 0 权重，全零方差退化为等权。
- `compute_risk_contributions(symbols, weights, cov_matrix)`：输出 `portfolio_volatility`、边际风险贡献 `mrc`、绝对风险贡献 `rc` 与风险占比 `rc_pct`（总和 1.0）。
- 扩展 `tests/test_portfolio_optimizer.py`：ERC 下各资产 `rc_pct` 与等风险 `1/N` 误差 `< 1e-2`、零方差退化、相关性对称性。
