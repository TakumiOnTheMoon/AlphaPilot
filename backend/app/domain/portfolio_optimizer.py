"""A11: pure-Python covariance shrinkage and portfolio weight optimization core.

Zero DB/IO dependencies and no heavy numerical packages. All solvers return non-negative
weights summing to 1.0. Research simulation only; no trading or ledger writes.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from typing import Any

EPS = 1e-12
MIN_VARIANCE = 1e-8


def _finite(value: Any) -> float:
    if value is None or isinstance(value, bool):
        return 0.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def compute_covariance_matrix(
    returns_matrix: Sequence[Sequence[float]], *, shrinkage: float = 0.1
) -> list[list[float]]:
    """Shrink sample covariance towards its diagonal: Σ = (1-λ)S + λ diag(S)."""
    lam = _finite(shrinkage)
    if not 0.0 <= lam <= 1.0:
        raise ValueError("shrinkage 必须在 0~1 之间")
    n = len(returns_matrix)
    if n == 0:
        return []
    t = len(returns_matrix[0]) if returns_matrix[0] else 0
    if any(len(row) != t for row in returns_matrix):
        raise ValueError("收益率矩阵各资产长度必须一致")
    data = [[_finite(v) for v in row] for row in returns_matrix]
    if t < 2:
        return [[MIN_VARIANCE if i == j else 0.0 for j in range(n)] for i in range(n)]
    means = [sum(row) / t for row in data]
    centered = [[v - means[i] for v in row] for i, row in enumerate(data)]
    denom = t - 1
    sample = [
        [sum(centered[i][k] * centered[j][k] for k in range(t)) / denom for j in range(n)]
        for i in range(n)
    ]
    cov: list[list[float]] = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            value = (1.0 - lam) * sample[i][j] + (lam * sample[i][i] if i == j else 0.0)
            cov[i][j] = value if math.isfinite(value) else 0.0
    for i in range(n):
        if cov[i][i] <= MIN_VARIANCE:
            cov[i][i] = MIN_VARIANCE
            for j in range(n):
                if j != i:
                    cov[i][j] = 0.0
                    cov[j][i] = 0.0
    return cov


def equal_weight(symbols: Sequence[str]) -> dict[str, float]:
    n = len(symbols)
    if n == 0:
        return {}
    w = 1.0 / n
    return {str(s): w for s in symbols}


def inverse_volatility(
    symbols: Sequence[str], cov_matrix: Sequence[Sequence[float]]
) -> dict[str, float]:
    """Inverse-volatility weights with a variance floor for zero-volatility assets."""
    n = len(symbols)
    if n == 0:
        return {}
    if len(cov_matrix) != n or any(len(row) != n for row in cov_matrix):
        raise ValueError("协方差矩阵维度与资产数不匹配")
    inv_vols = [1.0 / math.sqrt(max(_finite(cov_matrix[i][i]), MIN_VARIANCE)) for i in range(n)]
    total = sum(inv_vols)
    return {str(symbols[i]): inv_vols[i] / total for i in range(n)}


def project_to_capped_simplex(v: Sequence[float], cap: float = 1.0) -> list[float]:
    """Euclidean projection onto {0 <= w_i <= cap, sum(w) = 1} via bisection on θ."""
    n = len(v)
    if n == 0:
        return []
    c = _finite(cap)
    if c <= 0 or c * n < 1.0 - EPS:
        raise ValueError("单资产上限必须满足 max_weight * N >= 1")
    c = min(c, 1.0)
    vec = [_finite(x) for x in v]
    if n == 1:
        return [1.0]
    if c * n == 1.0:
        return [c] * n

    def _sum_clipped(theta: float) -> float:
        return sum(min(c, max(0.0, x - theta)) for x in vec)

    lo = min(x - c for x in vec)
    hi = max(x for x in vec)
    for _ in range(100):
        mid = (lo + hi) / 2.0
        if _sum_clipped(mid) > 1.0:
            lo = mid
        else:
            hi = mid
    theta = (lo + hi) / 2.0
    out = [min(c, max(0.0, x - theta)) for x in vec]
    total = sum(out)
    if total <= EPS:
        return [1.0 / n] * n
    out = [x / total for x in out]
    # Guard against tiny numerical cap violations after rescaling.
    if max(out) > c + 1e-9:
        excess = sum(max(0.0, x - c) for x in out)
        out = [min(c, x) for x in out]
        free = [i for i, x in enumerate(out) if x < c - EPS]
        add = excess / len(free) if free else 0.0
        for i in free:
            out[i] += add
    return out


def min_variance_pgd(
    symbols: Sequence[str],
    cov_matrix: Sequence[Sequence[float]],
    *,
    max_weight: float = 1.0,
    max_iter: int = 500,
    lr: float = 0.5,
    tol: float = 1e-8,
) -> dict[str, float]:
    """Deterministic projected gradient descent for min wᵀΣw over a capped simplex."""
    n = len(symbols)
    if n == 0:
        return {}
    if len(cov_matrix) != n or any(len(row) != n for row in cov_matrix):
        raise ValueError("协方差矩阵维度与资产数不匹配")
    cap = _finite(max_weight)
    if cap * n < 1.0 - EPS:
        raise ValueError("max_weight 必须 >= 1/N")
    if max_iter < 1 or lr <= 0:
        raise ValueError("max_iter 与 lr 必须为正")
    w = [1.0 / n] * n
    scale = max(
        [abs(_finite(cov_matrix[i][j])) for i in range(n) for j in range(n)] + [MIN_VARIANCE]
    )
    step = lr / (2.0 * n * scale)
    for _ in range(int(max_iter)):
        grad = [2.0 * sum(_finite(cov_matrix[i][j]) * w[j] for j in range(n)) for i in range(n)]
        candidate = project_to_capped_simplex([w[i] - step * grad[i] for i in range(n)], cap)
        if max(abs(candidate[i] - w[i]) for i in range(n)) < tol:
            w = candidate
            break
        w = candidate
    return {str(symbols[i]): w[i] for i in range(n)}


def custom_weights(symbols: Sequence[str], raw_weights: Mapping[str, float]) -> dict[str, float]:
    """Validate non-negative custom weights and normalize to sum 1.0."""
    n = len(symbols)
    if n == 0:
        return {}
    values: list[float] = []
    for sym in symbols:
        raw = raw_weights.get(str(sym), 0.0)
        number = _finite(raw)
        if number < 0:
            raise ValueError(f"资产 {sym} 权重不能为负")
        values.append(number)
    unknown = set(raw_weights) - {str(s) for s in symbols}
    if unknown:
        raise ValueError(f"包含未知标的权重: {', '.join(sorted(unknown))}")
    total = sum(values)
    if total <= EPS:
        raise ValueError("自定义权重总和必须大于 0")
    return {str(symbols[i]): values[i] / total for i in range(n)}


def factor_score_tilt(
    symbols: Sequence[str],
    scores: Mapping[str, float] | Sequence[float],
    tilt_strength: float = 0.5,
) -> dict[str, float]:
    """Softmax tilt of equal weights by cross-sectional F14/A10 total scores."""
    n = len(symbols)
    if n == 0:
        return {}
    strength = max(0.0, _finite(tilt_strength))
    raw = (
        [scores.get(str(s), 0.0) for s in symbols]
        if isinstance(scores, Mapping)
        else [scores[i] if i < len(scores) else 0.0 for i in range(n)]
    )
    vals = [_finite(v) for v in raw]
    if strength <= EPS or max(vals) - min(vals) <= EPS:
        return equal_weight(symbols)
    top = max(vals)
    exps = [math.exp(strength * (v - top)) for v in vals]
    total = sum(exps)
    return {str(symbols[i]): exps[i] / total for i in range(n)}


def compute_correlation_matrix(returns_matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    """N×N symmetric Pearson correlation matrix (diagonal 1.0, zero variance -> 0.0)."""
    sds = [statistics.pstdev([_finite(v) for v in row]) for row in returns_matrix]
    cov = compute_covariance_matrix(returns_matrix, shrinkage=0.0)
    n = len(returns_matrix)
    out: list[list[float]] = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i == j:
                out[i][j] = 1.0 if sds[i] > EPS else 0.0
            elif sds[i] > EPS and sds[j] > EPS:
                out[i][j] = round(max(-1.0, min(1.0, cov[i][j] / (sds[i] * sds[j]))), 6)
    return out


def equal_risk_contribution(
    symbols: Sequence[str],
    cov_matrix: Sequence[Sequence[float]],
    *,
    max_iter: int = 500,
    tol: float = 1e-7,
) -> dict[str, float]:
    """Solve ERC weights by deterministic multiplicative iterations (w_i ∝ 1/(Σw)_i)."""
    n = len(symbols)
    if n == 0:
        return {}
    if len(cov_matrix) != n or any(len(row) != n for row in cov_matrix):
        raise ValueError("协方差矩阵维度与资产数不匹配")
    cov = [[_finite(cov_matrix[i][j]) for j in range(n)] for i in range(n)]
    risky = [i for i in range(n) if cov[i][i] > MIN_VARIANCE]
    w = [0.0] * n
    m = len(risky)
    if m == 0:
        return equal_weight(symbols)
    scale = max([abs(cov[i][j]) for i in risky for j in risky] + [MIN_VARIANCE])
    y = [0.0] * m
    for _ in range(max(1, int(max_iter))):
        top = max(y)
        exps = [math.exp(v - top) for v in y]
        z_exps = sum(exps)
        active = [exps[k] / z_exps for k in range(m)]
        sw = [sum(cov[risky[k]][risky[j]] * active[j] for j in range(m)) for k in range(m)]
        grad = [active[k] * sw[k] / scale - 1.0 / m for k in range(m)]
        y = [y[k] - 0.5 * grad[k] for k in range(m)]
        if max(abs(g) for g in grad) < tol:
            break
    top = max(y)
    exps = [math.exp(v - top) for v in y]
    z_exps = sum(exps)
    active = [exps[k] / z_exps for k in range(m)]
    for idx, pos in enumerate(risky):
        w[pos] = active[idx]
    return {str(symbols[i]): w[i] for i in range(n)}


def compute_risk_contributions(
    symbols: Sequence[str],
    weights: Mapping[str, float],
    cov_matrix: Sequence[Sequence[float]],
) -> dict[str, Any]:
    """Portfolio volatility, marginal (MRC), absolute (RC) and percentage risk contributions."""
    n = len(symbols)
    if n == 0:
        return {"portfolio_volatility": 0.0, "mrc": [], "rc": [], "rc_pct": {}}
    if len(cov_matrix) != n or any(len(row) != n for row in cov_matrix):
        raise ValueError("协方差矩阵维度与资产数不匹配")
    w = [max(0.0, _finite(weights.get(str(s), 0.0))) for s in symbols]
    total_w = sum(w)
    if total_w <= EPS:
        w = [1.0 / n] * n
    else:
        w = [v / total_w for v in w]
    cov = [[_finite(cov_matrix[i][j]) for j in range(n)] for i in range(n)]
    sw = [sum(cov[i][j] * w[j] for j in range(n)) for i in range(n)]
    var = max(sum(w[i] * sw[i] for i in range(n)), 0.0)
    sigma = math.sqrt(var)
    mrc = [sw[i] / sigma if sigma > EPS else 0.0 for i in range(n)]
    rc = [w[i] * mrc[i] for i in range(n)]
    rc_total = sum(rc)
    rc_pct = (
        {str(symbols[i]): round(rc[i] / rc_total, 6) for i in range(n)}
        if rc_total > EPS
        else {str(s): 1.0 / n for s in symbols}
    )
    return {
        "portfolio_volatility": round(sigma, 8),
        "mrc": [round(v, 8) for v in mrc],
        "rc": [round(v, 8) for v in rc],
        "rc_pct": rc_pct,
    }
