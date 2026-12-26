"""F10: multi-strategy weighted blend backtest & aligned equity curve comparison."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, time, timedelta

import pytest

DATABASE_URL = os.environ.get("DATABASE_URL", "")
IS_PG = DATABASE_URL.startswith("postgresql")


def _pg_available() -> bool:
    if not IS_PG:
        return False
    try:
        from sqlalchemy import create_engine

        with create_engine(DATABASE_URL).connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available"),
]


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _bars(count: int, *, trend: float = 0.35):
    from app.domain.backtest import BacktestBar

    base = date(2026, 1, 1)
    return [
        BacktestBar(
            id=i + 1,
            trade_date=base + timedelta(days=i),
            open=round(100.0 + trend * i, 2),
            high=round(101.0 + trend * i, 2),
            low=round(99.0 + trend * i, 2),
            close=round(100.0 + trend * i, 2),
            volume=100000.0,
            disclosed_at=datetime.combine(base + timedelta(days=i), time(9, 0), tzinfo=UTC),
        )
        for i in range(count)
    ]


def test_normalize_blend_weights_and_manual_curve():
    from app.domain.strategy_blend import blend_equity_curves, normalize_blend_weights

    assert normalize_blend_weights({"MA_CROSS": 1.0, "MOMENTUM": 3.0}) == {
        "MA_CROSS": 0.25,
        "MOMENTUM": 0.75,
    }
    for bad in (
        {"MA_CROSS": 0.0, "MOMENTUM": 0.0},
        {"MA_CROSS": -1.0, "MOMENTUM": 2.0},
        {"UNKNOWN": 1.0, "MA_CROSS": 1.0},
    ):
        with pytest.raises(ValueError):
            normalize_blend_weights(bad)

    curves = {
        "MA_CROSS": [
            {"date": "2026-01-01", "equity": 100000.0},
            {"date": "2026-01-02", "equity": 110000.0},
        ],
        "MOMENTUM": [
            {"date": "2026-01-01", "equity": 100000.0},
            {"date": "2026-01-02", "equity": 90000.0},
        ],
    }
    result = blend_equity_curves(curves, {"MA_CROSS": 1.0, "MOMENTUM": 3.0}, initial_cash=100000.0)
    assert result.dates == ["2026-01-01", "2026-01-02"]
    assert result.blended_curve == [100000.0, 95000.0]
    assert result.blended_metrics["total_return_pct"] == -5.0
    assert result.strategy_curves["MA_CROSS"] == [100000.0, 110000.0]
    assert result.strategy_curves["MOMENTUM"] == [100000.0, 90000.0]


def test_run_strategy_blend_modes_and_degradation():
    from app.domain.strategy_blend import run_strategy_blend

    weights = {"MA_CROSS": 1.0, "MOMENTUM": 1.0, "bollinger_reversion": 2.0}
    for mode in ("stateless_target_weight", "stateful_event"):
        res = run_strategy_blend(_bars(80), weights, execution_mode=mode)
        assert res.execution_model == mode
        assert res.degraded_strategies == []
        assert abs(sum(res.normalized_weights.values()) - 1.0) < 1e-9
        assert len(res.dates) == len(res.blended_curve) == 80
        assert set(res.strategy_curves) == set(weights)
        assert all(len(v) == 80 for v in res.strategy_curves.values())

    short = run_strategy_blend(_bars(12), weights)
    assert "MA_CROSS" in short.degraded_strategies
    assert "bollinger_reversion" in short.degraded_strategies
    assert set(short.strategy_curves) == {"MOMENTUM"}

    with pytest.raises(ValueError):
        run_strategy_blend(_bars(5), weights)


def test_blend_strategies_api_and_validation():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    sid = client.get("/api/v1/securities", params={"limit": 1}).json()["items"][0]["security_id"]
    weights = {"MA_CROSS": 1.0, "MOMENTUM": 2.0, "rsi_reversion": 1.0}

    for mode in ("stateless_target_weight", "stateful_event"):
        resp = client.post(
            "/api/v1/backtest/blend-strategies",
            json={
                "symbol": sid,
                "weights": weights,
                "execution_mode": mode,
                "initial_capital": 200000,
                "fee_bps": 3.0,
            },
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["symbol"] == sid
        assert body["execution_model"] == mode
        assert abs(sum(body["normalized_weights"].values()) - 1.0) < 1e-9
        assert body["normalized_weights"]["MOMENTUM"] == 0.5
        assert len(body["dates"]) == len(body["blended_curve"]) > 0
        assert set(body["strategy_curves"]) == set(weights)
        assert all(len(v) == len(body["dates"]) for v in body["strategy_curves"].values())
        assert "sharpe_ratio" in body["blended_metrics"]

    zero = client.post(
        "/api/v1/backtest/blend-strategies",
        json={"symbol": sid, "weights": {"MA_CROSS": 0, "MOMENTUM": 0}},
    )
    assert zero.status_code == 422
    negative = client.post(
        "/api/v1/backtest/blend-strategies",
        json={"symbol": sid, "weights": {"MA_CROSS": -1, "MOMENTUM": 2}},
    )
    assert negative.status_code == 422
    unknown = client.post(
        "/api/v1/backtest/blend-strategies",
        json={"symbol": sid, "weights": {"MA_CROSS": 1, "UNKNOWN": 1}},
    )
    assert unknown.status_code == 422
    single = client.post(
        "/api/v1/backtest/blend-strategies",
        json={"symbol": sid, "weights": {"MA_CROSS": 1}},
    )
    assert single.status_code == 422
