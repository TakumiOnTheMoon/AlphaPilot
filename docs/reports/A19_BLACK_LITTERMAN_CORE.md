# A19 交付报告 — 纯 Python Black-Litterman 核心

> 规范：`AGENTS.md` §6.1；Commit `refactor(A19): add pure-Python Black-Litterman posterior optimizer core`。
> 基线：`0b3dcc9`（v0.20.0）；纯标准库矩阵运算，零 DB/IO，不接券商、不写账本。

## 完成内容

- `backend/app/domain/black_litterman.py`：
  - 矩阵工具 `mat_mul` / `mat_transpose` / `mat_add` / `mat_invert`（列主元 Gauss-Jordan + 奇异矩阵渐进微正则化保护）。
  - `compute_implied_equilibrium_returns(cov_matrix, market_weights, risk_aversion=2.5)`：$\Pi = \delta \Sigma w_{\text{mkt}}$。
  - `BLView` 与 `compute_black_litterman_posterior(cov_matrix, pi, views, tau=0.05)`：支持绝对观点与相对观点，`confidence ∈ [0.05, 0.99]` 映射为 $\Omega$ 对角线不确定性，经典闭式解输出 $\mu_{\text{BL}}$ 与 $\Sigma_{\text{BL}}$，无观点退化为先验均衡。
  - `solve_bl_weights`：复用 A11 `project_to_capped_simplex` 的确定性均值-方差 PGD，受 `max_weight` 约束。
- 单测 `backend/tests/test_black_litterman.py`：矩阵求逆、奇异保护、无观点退化、绝对观点方向性拉动、相对观点差值收敛、权重约束与异常校验。
