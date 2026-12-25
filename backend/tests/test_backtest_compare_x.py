"""DB-free tests for Phase X multi-strategy comparison + CSV export safety."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from app.domain.backtest import BacktestBar
from app.domain.export import csv_safe, render_csv
from app.domain.strategy_compare import (
    DEFAULT_STRATEGY_ORDER,
    EXECUTION_MODEL_STATELESS,
    STRATEGY_CAVEATS,
    StrategyConfig,
    compare_strategies_on_symbol,
    default_strategy_configs,
)


def _bars(closes: list[float]) -> list[BacktestBar]:
    start = date(2026, 1, 1)
    out = []
    for idx, close in enumerate(closes):
        d = date.fromordinal(start.toordinal() + idx)
        out.append(
            BacktestBar(
                id=idx + 1,
                trade_date=d,
                open=close,
                high=close + 0.5,
                low=close - 0.5,
                close=close,
                volume=1000,
                quality_status="ok",
                is_conflict=False,
                disclosed_at=datetime.combine(d, time(9, 0), tzinfo=UTC),
                source="mock",
            )
        )
    return out


def test_default_configs_cover_all_five_strategies():
    configs = default_strategy_configs()
    names = [c.strategy for c in configs]
    assert names == list(DEFAULT_STRATEGY_ORDER)
    assert set(names) == {
        "MA_CROSS",
        "MOMENTUM",
        "bollinger_reversion",
        "turtle_breakout",
        "rsi_reversion",
    }
    for cfg in configs:
        assert isinstance(cfg, StrategyConfig)
        assert cfg.params  # each has default params


def test_compare_strategies_all_five_consistency_and_caveats():
    # Oscillating series with both up and down moves so every strategy can trade.
    closes = [10.0 + (i % 12) * 0.6 - ((i // 12) * 0.2) for i in range(90)]
    result = compare_strategies_on_symbol(_bars(closes), security_id=1, code="600000", name="TEST")
    assert result.execution_model == EXECUTION_MODEL_STATELESS
    assert len(result.rows) == 5
    for row in result.rows:
        assert row.execution_model == EXECUTION_MODEL_STATELESS
        assert row.caveat  # every strategy has a caveat string
        assert row.caveat == STRATEGY_CAVEATS[row.strategy]
        assert "total_return_pct" in row.metrics
        assert "sharpe_ratio" in row.metrics
        assert "max_drawdown_pct" in row.metrics
        assert row.metrics["bar_count"] == len(closes)
    # turtle & rsi caveats explicitly mention the stateless approximation.
    turtle = next(r for r in result.rows if r.strategy == "turtle_breakout")
    rsi = next(r for r in result.rows if r.strategy == "rsi_reversion")
    assert "无状态" in turtle.caveat
    assert "无状态" in rsi.caveat
    # best_sharpe / lowest_drawdown point to an existing strategy.
    assert result.best_sharpe in DEFAULT_STRATEGY_ORDER
    assert result.lowest_drawdown in DEFAULT_STRATEGY_ORDER


def test_compare_strategies_rejects_unknown_strategy():
    with pytest.raises(ValueError):
        compare_strategies_on_symbol(
            _bars([10.0] * 30),
            configs=[StrategyConfig(strategy="CUSTOM_EVAL", params={})],
        )


def test_compare_strategies_custom_subset():
    closes = [10.0 + i * 0.3 for i in range(40)]
    configs = [
        StrategyConfig(strategy="MA_CROSS", params={"fast_window": 3, "slow_window": 8}),
        StrategyConfig(strategy="MOMENTUM", params={"lookback_window": 5, "threshold_pct": 1.0}),
    ]
    result = compare_strategies_on_symbol(_bars(closes), configs=configs)
    assert [r.strategy for r in result.rows] == ["MA_CROSS", "MOMENTUM"]


def test_compare_csv_export_is_formula_safe():
    headers = ["strategy", "label", "execution_model", "total_return_pct", "caveat"]
    rows = [
        ["MA_CROSS", "=cmd|' /C calc'!A0", EXECUTION_MODEL_STATELESS, 1.23, "无状态目标仓位"],
        ["MOMENTUM", "+2+3", EXECUTION_MODEL_STATELESS, -0.5, "@SUM(A1)"],
    ]
    csv_text = render_csv(headers, rows)
    lines = csv_text.splitlines()
    assert lines[0] == "strategy,label,execution_model,total_return_pct,caveat"
    # Formula-leading string cells are prefixed with a single quote.
    assert "'=cmd" in lines[1]
    assert "'+2+3" in lines[2]
    assert "'@SUM" in lines[2]
    # Numeric cells stay numeric (no leading quote).
    assert csv_safe(1.23) == "1.23"
    assert csv_safe(-0.5) == "-0.5"
