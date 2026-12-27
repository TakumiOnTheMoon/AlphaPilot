# A11 交付报告 — 纯 Python 矩阵运算与组合权重优化核心

> 规范：`AGENTS.md` §6.1；Commit `refactor(A11): add pure-Python covariance shrinkage and portfolio optimizer core`。
> 基线：`eb3bef9`；纯标准库实现，零 DB/IO、零重依赖。

## 完成内容

### 1. `domain/portfolio_optimizer.py`
- `compute_covariance_matrix(returns_matrix, shrinkage=0.1)`：N×T 对齐日收益率样本协方差向对角方差矩阵线性收缩 $\Sigma=(1-\lambda)S+\lambda\,\mathrm{diag}(S)$；`T<2`、零方差、非有限值安全退化为 `1e-8` 对角保护，绝不除零。
- `equal_weight`、`inverse_volatility`（零波动率下限 clamp）、`custom_weights`（非负校验、全零 `ValueError`）、`factor_score_tilt`（基于 F14/A10 横截面总分的 softmax 倾斜）。
- `project_to_capped_simplex(v, cap)`：二分法求解拉格朗日乘子 $\theta$ 使 $\sum\mathrm{clip}(v_i-\theta,0,\mathrm{cap})=1$，精确投影到 capped simplex。
- `min_variance_pgd`：确定性投影梯度下降求解 $\min_w w^\top\Sigma w$，约束 $0\le w_i\le\mathrm{max\_weight},\sum w_i=1$，按谱范数上界自适应步长，收敛判据 `tol=1e-8`。

### 2. 测试与验证
- `backend/tests/test_portfolio_optimizer.py`：capped 投影（`cap=0.4`）、收缩系数 `0/1` 与零方差退化、零协方差/单资产/高相关两资产最小方差闭式解误差 `< 1e-4`、全零自定义权重异常。

## 影响与边界
- 纯函数模块，不触碰账本表与迁移；为 F16/F17/F18 提供统一权重求解内核。
