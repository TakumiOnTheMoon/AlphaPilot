"""Phase X Stage 5: pure-function multi-strategy weight mixer + correlation matrix (DB-free).

Takes several sub-strategy daily-return series and a weight vector, validates/normalizes the
weights (non-negative, total > 0, reject all-zero), and computes the mixed portfolio's
total return, annualized return, Sharpe, max drawdown and pairwise Pearson correlation matrix.

Pure simulation only — never writes the ledger or places orders.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

TRADING_DAYS_PER_YEAR = 252
DEFAULT_RISK_FREE_RATE = 0.02
EPS = 1e-9

MIX_NOTE = (
    "多策略组合权重微调为纯模拟：按权重合成各子策略日收益并计算组合指标与相关性矩阵；"
    "权重自动归一化（拒绝全零），仅用于研究辅助，不构成投资建议或收益保证。"
)


@dataclass(frozen=True)
class MixStrategyInput:
    strategy: str
    label: str
    returns: Sequence[float]
    weight: float = 1.0


@dataclass
class MixResult:
    weights: dict[str, float] = field(default_factory=dict)
    total_return_pct: float = 0.0
    annualized_return_pct: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown_pct: float = 0.0
    bar_count: int = 0
    equity_curve: list[float] = field(default_factory=list)
    correlation_matrix: dict[str, dict[str, float | None]] = field(default_factory=dict)
    correlation_labels: list[str] = field(default_factory=list)
    notice: str = MIX_NOTE


def normalize_mix_weights(items: Sequence[MixStrategyInput]) -> dict[str, float]:
    """Validate + normalize weights: all non-negative, total > 0 (reject all-zero)."""
    if not items:
        raise ValueError("至少需要一个子策略")
    raw: dict[str, float] = {}
    for item in items:
        if item.weight < 0:
            raise ValueError(f"权重不能为负: {item.strategy}")
        raw[item.strategy] = float(item.weight)
    total = sum(raw.values())
    if total <= EPS:
        raise ValueError("权重之和必须大于 0（不能全为 0）")
    return {name: round(weight / total, 6) for name, weight in raw.items()}


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _stdev(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = _mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1))


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    n = min(len(xs), len(ys))
    if n < 2:
        return None
    x = xs[-n:]
    y = ys[-n:]
    mx = _mean(x)
    my = _mean(y)
    vx = sum((v - mx) ** 2 for v in x)
    vy = sum((v - my) ** 2 for v in y)
    if vx <= EPS or vy <= EPS:
        return None
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    return round(max(-1.0, min(1.0, cov / math.sqrt(vx * vy))), 4)


def _max_drawdown_pct(equity: Sequence[float]) -> float:
    peak = 0.0
    max_dd = 0.0
    for value in equity:
        peak = max(peak, value)
        if peak > EPS:
            max_dd = max(max_dd, (peak - value) / peak * 100.0)
    return round(max_dd, 2)


def _sharpe(returns: Sequence[float], risk_free_rate: float) -> float:
    if len(returns) < 2:
        return 0.0
    sd = _stdev(returns)
    if sd <= EPS:
        return 0.0
    daily_rf = risk_free_rate / TRADING_DAYS_PER_YEAR
    excess = _mean([r - daily_rf for r in returns])
    return round((excess / sd) * math.sqrt(TRADING_DAYS_PER_YEAR), 2)


def mix_strategy_returns(
    items: Sequence[MixStrategyInput],
    *,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
) -> MixResult:
    """Mix sub-strategy daily returns by normalized weights and compute portfolio metrics."""
    weights = normalize_mix_weights(items)
    # Tail-align all return series to the shortest length.
    min_len = min((len(item.returns) for item in items), default=0)
    if min_len < 2:
        return MixResult(weights=weights, bar_count=min_len)
    aligned = {item.strategy: list(item.returns)[-min_len:] for item in items}
    portfolio_returns: list[float] = []
    for idx in range(min_len):
        r = sum(weights[name] * aligned[name][idx] for name in aligned)
        portfolio_returns.append(r)

    equity: list[float] = [1.0]
    for r in portfolio_returns:
        equity.append(equity[-1] * (1.0 + r))
    total_return = (equity[-1] - 1.0) * 100.0
    n = len(portfolio_returns)
    annualized = (
        ((equity[-1]) ** (TRADING_DAYS_PER_YEAR / n) - 1.0) * 100.0
        if n > 0 and equity[-1] > 0
        else 0.0
    )

    names = [item.strategy for item in items]
    matrix: dict[str, dict[str, float | None]] = {}
    for a in names:
        matrix[a] = {}
        for b in names:
            if a == b:
                matrix[a][b] = 1.0
            else:
                matrix[a][b] = _pearson(aligned[a], aligned[b])

    return MixResult(
        weights=weights,
        total_return_pct=round(total_return, 2),
        annualized_return_pct=round(annualized, 2),
        sharpe_ratio=_sharpe(portfolio_returns, risk_free_rate),
        max_drawdown_pct=_max_drawdown_pct(equity),
        bar_count=n,
        equity_curve=[round(v, 4) for v in equity],
        correlation_matrix=matrix,
        correlation_labels=names,
    )
