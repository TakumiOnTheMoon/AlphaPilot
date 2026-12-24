"""DB-free unit tests for Phase P strategy preset payload validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.api.backtest_schemas import StrategyPresetCreate


def test_single_preset_accepts_valid_payload():
    p = StrategyPresetCreate(
        name="MA20",
        mode="single",
        strategy_type="MA_CROSS",
        params_json={"fast_window": 5, "slow_window": 20},
        symbols_json=[1],
    )
    assert p.mode == "single"
    assert p.symbols_json == [1]


def test_single_preset_rejects_more_than_one_symbol():
    with pytest.raises(ValidationError):
        StrategyPresetCreate(
            name="bad", mode="single", strategy_type="MA_CROSS", symbols_json=[1, 2]
        )


def test_portfolio_preset_requires_2_to_10_unique_symbols():
    ok = StrategyPresetCreate(
        name="pf",
        mode="portfolio",
        strategy_type="MOMENTUM",
        params_json={"lookback_window": 10, "threshold_pct": 2.0},
        symbols_json=[1, 2, 3],
    )
    assert ok.symbols_json == [1, 2, 3]
    with pytest.raises(ValidationError):
        StrategyPresetCreate(
            name="pf1", mode="portfolio", strategy_type="MA_CROSS", symbols_json=[1]
        )
    with pytest.raises(ValidationError):
        StrategyPresetCreate(
            name="pf11", mode="portfolio", strategy_type="MA_CROSS", symbols_json=list(range(1, 12))
        )
    with pytest.raises(ValidationError):
        StrategyPresetCreate(
            name="dup", mode="portfolio", strategy_type="MA_CROSS", symbols_json=[1, 1]
        )


def test_preset_rejects_unknown_mode():
    with pytest.raises(ValidationError):
        StrategyPresetCreate(name="x", mode="weird", strategy_type="MA_CROSS")


def test_preset_routes_registered():
    from app.main import app

    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/backtest/presets" in paths
    assert "/api/v1/backtest/presets/{preset_id}" in paths


def test_strategy_preset_model_table_name():
    from app.db.models import StrategyPreset

    assert StrategyPreset.__tablename__ == "strategy_presets"
    cols = {c.name for c in StrategyPreset.__table__.columns}
    assert {
        "id",
        "name",
        "mode",
        "strategy_type",
        "params_json",
        "symbols_json",
        "created_at",
    } <= cols
