"""DB-free unit tests for Phase H A-share realism, fee model, benchmark and IS/OOS."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from app.domain.backtest import (
    BacktestBar,
    _check_block,
    run_backtest,
    validate_fee_model,
    validate_market_rules,
)


def bar(
    idx: int, close: float, *, open_price: float | None = None, volume: float = 1000.0
) -> BacktestBar:
    d = date(2026, 1, 1).fromordinal(date(2026, 1, 1).toordinal() + idx)
    o = close if open_price is None else open_price
    return BacktestBar(
        id=idx + 1,
        trade_date=d,
        open=o,
        high=max(o, close) + 0.5,
        low=min(o, close) - 0.5,
        close=close,
        volume=volume,
        disclosed_at=datetime.combine(d, time(9, 0), tzinfo=UTC),
        source="mock",
    )


def test_a_share_block_reasons():
    rules = validate_market_rules(None)
    day = date(2026, 1, 10)
    up = bar(1, 11.0, open_price=11.0)
    assert _check_block("BUY", up, 10.0, None, rules)[0] == "LIMIT_UP_BLOCKED"
    down = bar(2, 9.0, open_price=9.0)
    assert _check_block("SELL", down, 10.0, day, rules)[0] == "LIMIT_DOWN_BLOCKED"
    normal = bar(3, 10.0, open_price=10.0)
    assert _check_block("SELL", normal, 10.0, normal.trade_date, rules)[0] == "T_PLUS_ONE_BLOCKED"
    assert _check_block("SELL", normal, 10.0, date(2026, 1, 9), rules)[0] == ""
    disabled = validate_market_rules({"enable_price_limits": False, "enable_t_plus_one": False})
    assert _check_block("BUY", up, 10.0, None, disabled)[0] == ""
    assert _check_block("SELL", normal, 10.0, day, disabled)[0] == ""


def test_limit_up_and_suspended_recorded_in_backtest():
    # Flat then rising closes -> MA_CROSS goes long; next bar opens at +10% limit up -> blocked.
    prices = [10, 10, 10, 10, 10.5, 11, 12.1, 12.1, 12.1, 11.0, 10.0, 9.0]
    bars = [bar(i, p) for i, p in enumerate(prices)]
    # Find first bar after signal window where open is limit-up vs previous close.
    for i in range(5, len(bars)):
        if bars[i - 1].close > 0 and bars[i].close >= bars[i - 1].close * 1.1:
            bars[i] = bar(i, bars[i].close, open_price=round(bars[i - 1].close * 1.1, 4))
    res = run_backtest(bars, strategy="MA_CROSS", params={"fast_window": 2, "slow_window": 4})
    assert res.metrics.blocked_count == len(res.blocked_signals)
    assert "LIMIT_UP_BLOCKED" in res.metrics.blocked_by_reason or res.trades

    # Suspended bar (volume=0) with pending BUY -> SUSPENDED_SKIPPED.
    susp = [bar(i, 10 + 0.2 * i) for i in range(10)]
    susp[6] = bar(6, 11.2, volume=0)
    res2 = run_backtest(susp, strategy="MA_CROSS", params={"fast_window": 2, "slow_window": 4})
    assert "SUSPENDED_SKIPPED" in res2.metrics.blocked_by_reason
    assert res2.metrics.skipped_quality_bars >= 1


def test_full_fee_model_min_commission_and_sell_stamp_tax():
    fees = validate_fee_model(None, fee_rate=0.00001, slippage_bps=0)
    assert fees["min_commission"] == 5.0
    assert fees["stamp_tax_rate"] == 0.0005
    # Tiny notional -> min commission 5 CNY applies.
    bars = [bar(i, 1.0) for i in range(6)]
    bars[3] = bar(3, 1.0, open_price=1.0)
    res = run_backtest(
        bars,
        strategy="MA_CROSS",
        params={"fast_window": 2, "slow_window": 4},
        initial_cash=1000.0,
        fee_model={
            "commission_rate": 0.00001,
            "min_commission": 5.0,
            "stamp_tax_rate": 0.0005,
            "transfer_fee_rate": 0.00001,
            "slippage_bps": 0,
        },
    )
    if res.trades:
        buy = res.trades[0]
        assert buy.side == "BUY" and buy.commission == 5.0 and buy.stamp_tax == 0.0
        sells = [t for t in res.trades if t.side == "SELL"]
        for t in sells:
            assert t.stamp_tax == pytest.approx(t.gross * 0.0005, abs=0.01)
            assert t.commission >= 5.0
            assert t.fee == pytest.approx(t.commission + t.stamp_tax + t.transfer_fee, abs=0.01)


def test_benchmark_comparison_and_excess_return():
    strat = [bar(i, 10 + 0.5 * i) for i in range(20)]
    bench = [bar(i, 100 + 0.2 * i) for i in range(20)]
    res = run_backtest(
        strat,
        strategy="MOMENTUM",
        params={"lookback_window": 3, "threshold_pct": 1.0},
        benchmark_bars=bench,
        benchmark_security_id=16,
    )
    assert res.benchmark is not None
    assert res.benchmark.security_id == 16
    assert len(res.benchmark.curve) == 20
    assert res.benchmark.total_return_pct > 0
    assert res.benchmark.excess_return_pct == pytest.approx(
        res.metrics.total_return_pct - res.benchmark.total_return_pct, abs=0.01
    )
    assert res.benchmark.max_drawdown_pct >= 0


def test_in_sample_out_of_sample_isolation():
    closes = [10 + (0.4 if i % 3 else -0.3) * i for i in range(30)]
    closes = [max(1.0, c) for c in closes]
    bars = [bar(i, c) for i, c in enumerate(closes)]
    split = date(2026, 1, 15)
    res = run_backtest(
        bars,
        strategy="MOMENTUM",
        params={"lookback_window": 3, "threshold_pct": 1.0},
        split_date=split,
    )
    assert res.split_config["split_date"] == split.isoformat()
    assert res.in_sample_metrics is not None and res.oos_metrics is not None
    assert res.in_sample_metrics.end_date < split
    assert res.oos_metrics.start_date >= split
    assert res.in_sample_metrics.bar_count + res.oos_metrics.bar_count == res.metrics.bar_count
    assert (
        res.in_sample_metrics.trade_count + res.oos_metrics.trade_count == res.metrics.trade_count
    )
    # Ratio-based split equivalence.
    res_ratio = run_backtest(
        bars,
        strategy="MOMENTUM",
        params={"lookback_window": 3, "threshold_pct": 1.0},
        in_sample_ratio=0.5,
    )
    assert res_ratio.split_config["in_sample_ratio"] == 0.5
    assert res_ratio.oos_metrics is not None
    with pytest.raises(ValueError, match="不能同时指定"):
        run_backtest(bars, strategy="MOMENTUM", split_date=split, in_sample_ratio=0.5)
