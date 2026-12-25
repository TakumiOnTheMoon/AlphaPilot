"""Phase Y Stage 3 DB-free tests: stress-test scenarios, rolling risk and drawdowns."""

from __future__ import annotations

import math

from app.domain.risk_stress import (
    SCENARIO_ORDER,
    run_stress_test,
)


def _returns(n: int, freq: float = 0.03, drift: float = 0.0003) -> list[float]:
    out: list[float] = []
    for i in range(n):
        out.append(drift + freq * math.sin(i * 0.4) + 0.01 * math.cos(i * 1.1))
    return out


def _dates(n: int) -> list[str]:
    return [f"2026-01-{(i % 28) + 1:02d}" for i in range(n)]


def test_scenarios_cover_all_four():
    res = run_stress_test(_returns(120))
    assert [s.scenario for s in res.scenarios] == list(SCENARIO_ORDER)
    for s in res.scenarios:
        assert s.before and s.after
        for key in (
            "total_return_pct",
            "annualized_return_pct",
            "sharpe_ratio",
            "max_drawdown_pct",
            "var_95",
            "cvar_95",
        ):
            assert key in s.before
            assert key in s.after


def test_vol_spike_is_deterministic_with_seed():
    r = _returns(100)
    a = run_stress_test(r, scenarios=["vol_spike_2x"], seed=42)
    b = run_stress_test(r, scenarios=["vol_spike_2x"], seed=42)
    assert a.scenarios[0].after == b.scenarios[0].after
    assert a.scenarios[0].equity_curve == b.scenarios[0].equity_curve


def test_high_slippage_equity_monotonic_non_increasing():
    r = _returns(60)
    res = run_stress_test(r, scenarios=["liquidity_slippage"])
    slipped = res.scenarios[0]
    # Slippage only subtracts cost -> total return cannot exceed the unshocked return.
    assert slipped.after["total_return_pct"] <= slipped.before["total_return_pct"] + 1e-9
    # Equity curve endpoints are non-increasing vs the base (base ends at its own equity).
    base_curve_end = 1.0
    for x in r:
        base_curve_end *= 1.0 + x
    assert slipped.equity_curve[-1] <= base_curve_end + 1e-9


def test_correlation_to_one_increases_or_preserves_volatility():
    # Two anti-correlated components produce a low-volatility portfolio; correlation->1 raises
    # the portfolio's volatility toward the standalone volatility.
    a = _returns(120, freq=0.04)
    b = [-x for x in a]
    portfolio = [(x + y) / 2 for x, y in zip(a, b, strict=True)]  # near-zero vol
    from app.domain.risk_stress import _apply_correlation_to_one, _stdev

    shocked = _apply_correlation_to_one(portfolio, [a, b])
    assert _stdev(shocked) >= _stdev(portfolio)
    assert _stdev(shocked) > 0  # diversified vol was (near) zero, shocked vol is larger


def test_cvar_le_var():
    res = run_stress_test(_returns(120), scenarios=["equity_crash_20"])
    after = res.scenarios[0].after
    assert after["var_95"] is not None and after["cvar_95"] is not None
    assert after["cvar_95"] <= after["var_95"] + 1e-9


def test_top_drawdowns_sorted_and_recovery_days_correct():
    r = _returns(200)
    res = run_stress_test(r, dates=_dates(200), scenarios=["equity_crash_20"], window=60)
    assert 1 <= len(res.top_drawdowns) <= 5
    depths = [ep.depth_pct for ep in res.top_drawdowns]
    assert depths == sorted(depths, reverse=True)
    for ep in res.top_drawdowns:
        assert ep.depth_pct > 0
        assert ep.duration_days >= 1
        if ep.recovered:
            assert ep.recovery_days is not None and ep.recovery_days >= 0
            assert ep.recovery_date is not None


def test_rolling_metrics_window_and_length():
    r = _returns(120)
    res = run_stress_test(r, scenarios=["equity_crash_20"], window=60)
    # rolling window 60 over 120 returns -> 120-60+1 = 61 points
    assert len(res.rolling) == 120 - 60 + 1
    for pt in res.rolling:
        assert "rolling_volatility_pct" in pt
        assert "rolling_sharpe" in pt
        assert "rolling_max_drawdown_pct" in pt
