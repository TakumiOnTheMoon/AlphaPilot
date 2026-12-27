"""A21: Spearman Rank IC and multi-portfolio arena helpers."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.domain.factor_engine import compute_factor_ic_summary, compute_spearman_rank_ic
from app.domain.portfolio_backtest import compare_portfolio_strategies


def test_spearman_rank_ic_ties_and_extremes():
    assert compute_spearman_rank_ic([1, 2, 3, 4], [2, 4, 6, 8]) == pytest.approx(1.0, abs=1e-6)
    assert compute_spearman_rank_ic([1, 2, 3, 4], [8, 6, 4, 2]) == pytest.approx(-1.0, abs=1e-6)
    assert compute_spearman_rank_ic([1, 1, 1, 1], [1, 2, 3, 4]) is None
    assert compute_spearman_rank_ic([1, 2], [1, 2]) is None
    # Tied values use average ranks.
    assert compute_spearman_rank_ic([1, 1, 2, 3], [1, 2, 3, 4]) is not None

    rows = [
        {
            **{
                f: {"raw": v}
                for f, v in {
                    "trend_score": 1,
                    "sharpe": 4,
                    "annualized_volatility": 1,
                    "max_drawdown": 1,
                    "alpha": 1,
                    "signal_confluence": 4,
                }.items()
            },
            "factor_breakdown": {
                f: {"raw": v}
                for f, v in {
                    "trend_score": 1,
                    "sharpe": 4,
                    "annualized_volatility": 1,
                    "max_drawdown": 1,
                    "alpha": 1,
                    "signal_confluence": 4,
                }.items()
            },
            "fwd_return_20d": 0.01,
        },
        {
            "factor_breakdown": {
                f: {"raw": v}
                for f, v in {
                    "trend_score": 2,
                    "sharpe": 3,
                    "annualized_volatility": 2,
                    "max_drawdown": 2,
                    "alpha": 2,
                    "signal_confluence": 3,
                }.items()
            },
            "fwd_return_20d": 0.02,
        },
        {
            "factor_breakdown": {
                f: {"raw": v}
                for f, v in {
                    "trend_score": 3,
                    "sharpe": 2,
                    "annualized_volatility": 3,
                    "max_drawdown": 3,
                    "alpha": 3,
                    "signal_confluence": 2,
                }.items()
            },
            "fwd_return_20d": 0.03,
        },
        {
            "factor_breakdown": {
                f: {"raw": v}
                for f, v in {
                    "trend_score": 4,
                    "sharpe": 1,
                    "annualized_volatility": 4,
                    "max_drawdown": 4,
                    "alpha": 4,
                    "signal_confluence": 1,
                }.items()
            },
            "fwd_return_20d": 0.04,
        },
    ]
    summary = compute_factor_ic_summary(rows)
    assert summary["has_ic"] is True
    assert len(summary["factors"]) == 6
    by_f = {f["factor"]: f for f in summary["factors"]}
    assert by_f["trend_score"]["verdict"] == "effective"
    assert by_f["sharpe"]["verdict"] == "reversed"
    assert by_f["alpha"]["sample_count"] == 4


def test_compare_portfolio_strategies_alignment():
    n = 80
    dates = [(date(2025, 1, 1) + timedelta(days=i)).isoformat() for i in range(n)]
    prices = {
        "A": [100.0 * (1.0 + 0.005 * (i % 5) - 0.002 * (i % 3)) for i in range(n)],
        "B": [100.0 * (1.0 - 0.004 * (i % 4) + 0.003 * (i % 6)) for i in range(n)],
    }
    configs = [
        {"name": "等权", "allocation_method": "equal_weight"},
        {"name": "逆波动", "allocation_method": "inverse_vol"},
        {"name": "风险平价", "allocation_method": "erc"},
    ]
    res = compare_portfolio_strategies(dates, prices, configs)
    assert len(res["strategies"]) == 3
    assert all(len(s["curve"]) == n for s in res["strategies"])
    assert all(abs(s["curve"][0] - 1.0) < 1e-9 for s in res["strategies"])
    assert len(res["comparison_table"]) == 3
    assert len(res["pairwise_win_rates"]) == 3
    assert all(0 <= x["win_rate_pct"] <= 100 for x in res["pairwise_win_rates"])

    with pytest.raises(ValueError):
        compare_portfolio_strategies(dates, prices, [configs[0]])
