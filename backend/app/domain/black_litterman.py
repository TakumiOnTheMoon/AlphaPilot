"""A19: pure-Python linear algebra + Black-Litterman view blending core (zero DB/IO).

Standard library only: Gauss-Jordan inversion with partial pivoting and micro-regularization,
implied equilibrium returns, absolute/relative views with confidence-mapped uncertainty,
posterior mean/covariance, and capped-simplex mean-variance optimization via A11 projection.
Research aid only; never trades or writes ledger.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.portfolio_optimizer import project_to_capped_simplex

EPS = 1e-12
MIN_VARIANCE = 1e-8
TRADING_DAYS_PER_YEAR = 252


def _finite(value: Any) -> float:
    if value is None or isinstance(value, bool):
        return 0.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def mat_transpose(a: Sequence[Sequence[float]]) -> list[list[float]]:
    if not a:
        return []
    cols = len(a[0])
    if any(len(row) != cols for row in a):
        raise ValueError("矩阵行长度不一致")
    return [[a[i][j] for i in range(len(a))] for j in range(cols)]


def mat_add(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> list[list[float]]:
    if len(a) != len(b) or any(len(a[i]) != len(b[i]) for i in range(len(a))):
        raise ValueError("矩阵维度不匹配")
    return [[_finite(a[i][j]) + _finite(b[i][j]) for j in range(len(a[i]))] for i in range(len(a))]


def mat_mul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> list[list[float]]:
    if not a or not b:
        return []
    rows, inner, cols = len(a), len(b), len(b[0])
    if any(len(row) != inner for row in a) or any(len(row) != cols for row in b):
        raise ValueError("矩阵维度不匹配")
    return [
        [sum(_finite(a[i][k]) * _finite(b[k][j]) for k in range(inner)) for j in range(cols)]
        for i in range(rows)
    ]


def mat_invert(
    matrix: Sequence[Sequence[float]], *, ridge: float = MIN_VARIANCE, max_attempts: int = 6
) -> list[list[float]]:
    """Gauss-Jordan inversion with partial pivoting; adds micro-ridge if singular."""
    n = len(matrix)
    if n == 0:
        return []
    if any(len(row) != n for row in matrix):
        raise ValueError("仅支持方阵求逆")
    base = [[_finite(v) for v in row] for row in matrix]
    scale = max([abs(base[i][j]) for i in range(n) for j in range(n)] + [1.0])
    for attempt in range(max_attempts + 1):
        jitter = 0.0 if attempt == 0 else ridge * scale * (10.0 ** (attempt - 1))
        aug = [base[i][:] + [1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
        for i in range(n):
            aug[i][i] += jitter
        singular = False
        for col in range(n):
            pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
            if abs(aug[pivot][col]) < EPS:
                singular = True
                break
            if pivot != col:
                aug[col], aug[pivot] = aug[pivot], aug[col]
            div = aug[col][col]
            aug[col] = [v / div for v in aug[col]]
            for row in range(n):
                if row == col:
                    continue
                factor = aug[row][col]
                if factor != 0.0:
                    aug[row] = [aug[row][k] - factor * aug[col][k] for k in range(2 * n)]
        if not singular:
            return [row[n:] for row in aug]
    raise ValueError("矩阵奇异且正则化后仍不可逆")


@dataclass(frozen=True)
class BLView:
    kind: str  # absolute | relative
    expected_return: float  # annualized decimal (absolute return or relative spread)
    confidence: float = 0.5  # 0.05 ~ 0.99
    symbol: str | None = None
    outperform: str | None = None
    underperform: str | None = None


def compute_implied_equilibrium_returns(
    cov_matrix: Sequence[Sequence[float]],
    market_weights: Mapping[str, float],
    *,
    risk_aversion: float = 2.5,
) -> dict[str, float]:
    """Reverse-optimize implied equilibrium returns: Pi = delta * Sigma * w_mkt."""
    n = len(cov_matrix)
    if n == 0 or any(len(row) != n for row in cov_matrix):
        raise ValueError("协方差矩阵维度不合法")
    if risk_aversion <= 0:
        raise ValueError("risk_aversion 必须 > 0")
    syms = list(market_weights.keys())
    if len(syms) != n:
        raise ValueError("market_weights 与协方差矩阵维度不一致")
    w = [_finite(market_weights[s]) for s in syms]
    ws = sum(w)
    if ws <= EPS:
        raise ValueError("market_weights 总和必须 > 0")
    w = [v / ws for v in w]
    return {
        syms[i]: round(risk_aversion * sum(_finite(cov_matrix[i][j]) * w[j] for j in range(n)), 8)
        for i in range(n)
    }


def _view_matrix(
    symbols: Sequence[str],
    views: Sequence[BLView],
    cov_matrix: Sequence[Sequence[float]],
    tau: float,
) -> tuple[list[list[float]], list[float], list[float], list[dict[str, Any]]]:
    n, k = len(symbols), len(views)
    idx = {s: i for i, s in enumerate(symbols)}
    p = [[0.0] * n for _ in range(k)]
    q = [0.0] * k
    omega = [0.0] * k
    meta: list[dict[str, Any]] = []
    for row, view in enumerate(views):
        conf = min(0.99, max(0.05, _finite(view.confidence) or 0.5))
        if view.kind == "absolute":
            if view.symbol not in idx:
                raise ValueError(f"绝对观点标的不在资产池: {view.symbol}")
            p[row][idx[str(view.symbol)]] = 1.0
        elif view.kind == "relative":
            if view.outperform not in idx or view.underperform not in idx:
                raise ValueError("相对观点标的必须都在资产池内")
            p[row][idx[str(view.outperform)]] = 1.0
            p[row][idx[str(view.underperform)]] = -1.0
        else:
            raise ValueError(f"不支持的观点类型: {view.kind}")
        q[row] = _finite(view.expected_return)
        pv = p[row]
        prior_var = sum(
            pv[i] * pv[j] * tau * _finite(cov_matrix[i][j]) for i in range(n) for j in range(n)
        )
        omega[row] = max(MIN_VARIANCE, (1.0 - conf) / conf * max(prior_var, MIN_VARIANCE))
        meta.append({"kind": view.kind, "confidence": conf, "omega": round(omega[row], 10)})
    return p, q, omega, meta


def compute_black_litterman_posterior(
    cov_matrix: Sequence[Sequence[float]],
    pi: Mapping[str, float],
    views: Sequence[BLView],
    *,
    tau: float = 0.05,
) -> dict[str, Any]:
    """Classic Black-Litterman closed-form posterior mean and covariance."""
    syms = list(pi.keys())
    n = len(syms)
    if n == 0 or len(cov_matrix) != n or any(len(row) != n for row in cov_matrix):
        raise ValueError("协方差矩阵与先验收益维度不一致")
    if tau <= 0:
        raise ValueError("tau 必须 > 0")
    sigma = [[_finite(cov_matrix[i][j]) for j in range(n)] for i in range(n)]
    pi_vec = [_finite(pi[s]) for s in syms]
    if not views:
        return {
            "posterior_returns": {s: round(pi_vec[i], 8) for i, s in enumerate(syms)},
            "posterior_covariance": [[round(v, 10) for v in row] for row in sigma],
            "views": [],
        }
    p, q, omega, meta = _view_matrix(syms, views, sigma, tau)
    tau_sigma = [[tau * sigma[i][j] for j in range(n)] for i in range(n)]
    omega_diag = [
        [omega[i] if i == j else 0.0 for j in range(len(views))] for i in range(len(views))
    ]
    s = mat_add(mat_mul(mat_mul(p, tau_sigma), mat_transpose(p)), omega_diag)
    s_inv = mat_invert(s)
    diff = [q[i] - sum(p[i][j] * pi_vec[j] for j in range(n)) for i in range(len(views))]
    adjustment = mat_mul(mat_mul(mat_mul(tau_sigma, mat_transpose(p)), s_inv), [[v] for v in diff])
    mu = [pi_vec[i] + adjustment[i][0] for i in range(n)]
    cov_adj = mat_mul(mat_mul(mat_mul(tau_sigma, mat_transpose(p)), s_inv), mat_mul(p, tau_sigma))
    sigma_bl = [[sigma[i][j] + tau_sigma[i][j] - cov_adj[i][j] for j in range(n)] for i in range(n)]
    return {
        "posterior_returns": {s: round(mu[i], 8) for i, s in enumerate(syms)},
        "posterior_covariance": [[round(v, 10) for v in row] for row in sigma_bl],
        "views": meta,
    }


def solve_bl_weights(
    symbols: Sequence[str],
    expected_returns: Mapping[str, float],
    cov_matrix: Sequence[Sequence[float]],
    *,
    risk_aversion: float = 2.5,
    max_weight: float = 1.0,
    max_iter: int = 500,
) -> dict[str, float]:
    """Mean-variance PGD over capped simplex: max muᵀw - (delta/2) wᵀΣw."""
    n = len(symbols)
    if n == 0:
        return {}
    if risk_aversion <= 0 or max_weight * n < 1.0 - EPS:
        raise ValueError("risk_aversion 必须 > 0 且 max_weight >= 1/N")
    mu = [_finite(expected_returns.get(s, 0.0)) for s in symbols]
    mu_scale = max([abs(v) for v in mu] + [EPS])
    cov = [[_finite(cov_matrix[i][j]) for j in range(n)] for i in range(n)]
    cov_scale = max([abs(cov[i][j]) for i in range(n) for j in range(n)] + [MIN_VARIANCE])
    w = [1.0 / n] * n
    step = 0.5 / (risk_aversion * cov_scale * n + mu_scale + EPS)
    for _ in range(max(1, int(max_iter))):
        sw = [sum(cov[i][j] * w[j] for j in range(n)) for i in range(n)]
        grad = [mu[i] - risk_aversion * sw[i] for i in range(n)]
        cand = project_to_capped_simplex([w[i] + step * grad[i] for i in range(n)], max_weight)
        if max(abs(cand[i] - w[i]) for i in range(n)) < 1e-9:
            w = cand
            break
        w = cand
    return {str(symbols[i]): w[i] for i in range(n)}
