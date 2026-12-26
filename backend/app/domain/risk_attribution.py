"""F12: pure-function portfolio risk attribution (monthly returns, drawdowns, contributions)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.domain.equity_metrics import _to_values, extract_drawdown_periods


@dataclass(frozen=True)
class MonthlyReturns:
    years: list[int] = field(default_factory=list)
    months: list[int] = field(default_factory=lambda: list(range(1, 13)))
    matrix: list[list[float | None]] = field(default_factory=list)
    items: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class RiskAttributionResult:
    top_drawdowns: list[dict[str, Any]]
    monthly: MonthlyReturns
    contributions: list[dict[str, Any]]
    blended_total_return_pct: float
    total_contribution_pct: float


def build_monthly_returns(dates: Sequence[str], curve: Sequence[Any]) -> MonthlyReturns:
    """Compute month-end-to-month-end returns and a year x month matrix (missing = None)."""
    values = _to_values(curve)
    points = [(str(d), v) for d, v in zip(dates, values, strict=False) if d is not None]
    if not points:
        return MonthlyReturns()
    by_month: dict[str, float] = {}
    for day, value in points:
        by_month[day[:7]] = value
    ordered_months = sorted(by_month.keys())
    items: list[dict[str, Any]] = []
    prev_value = points[0][1]
    for key in ordered_months:
        end_value = by_month[key]
        ret = (end_value - prev_value) / prev_value * 100.0 if prev_value > 0 else 0.0
        year, month = (int(part) for part in key.split("-"))
        items.append({"year": year, "month": month, "return_pct": round(ret, 2)})
        prev_value = end_value
    years = sorted({item["year"] for item in items})
    matrix: list[list[float | None]] = [[None for _ in range(12)] for _ in years]
    year_index = {year: idx for idx, year in enumerate(years)}
    for item in items:
        matrix[year_index[item["year"]]][item["month"] - 1] = item["return_pct"]
    return MonthlyReturns(years=years, matrix=matrix, items=items)


def compute_strategy_contributions(
    strategy_curves: Mapping[str, Sequence[float]],
    normalized_weights: Mapping[str, float],
) -> list[dict[str, Any]]:
    """Weight x strategy total return for each strategy (aligned curve start -> end)."""
    contributions: list[dict[str, Any]] = []
    for strategy, curve in strategy_curves.items():
        values = _to_values(curve)
        weight = float(normalized_weights.get(strategy, 0.0))
        if not values or values[0] <= 0:
            ret = 0.0
        else:
            ret = (values[-1] - values[0]) / values[0] * 100.0
        contributions.append(
            {
                "strategy": strategy,
                "weight": round(weight, 6),
                "weight_pct": round(weight * 100.0, 2),
                "strategy_return_pct": round(ret, 2),
                "contribution_pct": round(weight * ret, 2),
            }
        )
    contributions.sort(key=lambda item: (-item["contribution_pct"], item["strategy"]))
    return contributions


def compute_risk_attribution(
    dates: Sequence[str],
    blended_curve: Sequence[Any],
    strategy_curves: Mapping[str, Sequence[float]],
    normalized_weights: Mapping[str, float],
    *,
    top_n: int = 3,
) -> RiskAttributionResult:
    """Combine top drawdowns, monthly returns and weighted return contributions."""
    values = _to_values(blended_curve)
    total_return = (
        round((values[-1] - values[0]) / values[0] * 100.0, 2)
        if len(values) >= 2 and values[0] > 0
        else 0.0
    )
    contributions = compute_strategy_contributions(strategy_curves, normalized_weights)
    return RiskAttributionResult(
        top_drawdowns=extract_drawdown_periods(dates, blended_curve, top_n=top_n),
        monthly=build_monthly_returns(dates, blended_curve),
        contributions=contributions,
        blended_total_return_pct=total_return,
        total_contribution_pct=round(sum(c["contribution_pct"] for c in contributions), 2),
    )
