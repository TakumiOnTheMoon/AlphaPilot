"""F16: multi-asset drift-and-rebalance backtest engine and API."""

from __future__ import annotations

import os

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


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _dates(n: int) -> list[str]:
    from datetime import date, timedelta

    start = date(2025, 1, 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(n)]


def test_buy_and_hold_identity_no_lookahead_and_costs():
    from app.domain.portfolio_backtest import run_portfolio_rebalance_backtest

    dates = _dates(60)
    a = [100.0 * (1.01**i) for i in range(60)]
    b = [100.0 * (0.99**i) for i in range(60)]
    zero = run_portfolio_rebalance_backtest(
        dates, [a, b], ["A", "B"], rebalance_freq="buy_and_hold", fee_bps=0, slippage_bps=0
    )
    expected = [50000 * (a[t] / a[0] + b[t] / b[0]) for t in range(60)]
    assert zero["portfolio_curve"] == pytest.approx(expected, abs=0.01)
    assert zero["rebalance_count"] == 1
    assert zero["total_cost_pct"] == 0.0

    # Changing future prices must not change the first rebalance target weight.
    base = run_portfolio_rebalance_backtest(
        dates, [a, b], ["A", "B"], rebalance_freq="monthly", allocation_method="inverse_vol"
    )
    b_future = list(b)
    b_future[30:] = [x * 3 for x in b_future[30:]]
    changed = run_portfolio_rebalance_backtest(
        dates, [a, b_future], ["A", "B"], rebalance_freq="monthly", allocation_method="inverse_vol"
    )
    assert (
        base["rebalance_events"][0]["target_weights"]
        == changed["rebalance_events"][0]["target_weights"]
    )

    # Higher friction strictly reduces terminal equity.
    cheap = run_portfolio_rebalance_backtest(
        dates, [a, b], ["A", "B"], rebalance_freq="weekly", fee_bps=1, slippage_bps=0
    )
    pricey = run_portfolio_rebalance_backtest(
        dates, [a, b], ["A", "B"], rebalance_freq="weekly", fee_bps=50, slippage_bps=20
    )
    assert pricey["portfolio_curve"][-1] < cheap["portfolio_curve"][-1]
    assert pricey["total_cost_pct"] > cheap["total_cost_pct"]

    # Period detection for weekly / monthly / quarterly.
    long_dates = _dates(200)
    a_long = [100.0 * (1.001**i) for i in range(200)]
    b_long = [100.0 * (0.999**i) for i in range(200)]
    for freq in ("weekly", "monthly", "quarterly"):
        res = run_portfolio_rebalance_backtest(
            long_dates, [a_long, b_long], ["A", "B"], rebalance_freq=freq
        )
        assert res["rebalance_count"] >= 2


@pytest.mark.integration
@pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available")
def test_portfolio_backtest_api_and_validation():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 15}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    resp = client.post("/api/v1/portfolio/backtest", json={"symbols": ids})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["dates"]) >= 20
    assert len(body["portfolio_curve"]) == len(body["dates"])
    assert "sharpe_ratio" in body["metrics"] and "max_drawdown_pct" in body["metrics"]
    assert "top_vs_bottom_spread_pct" not in body
    assert len(body["drawdowns"]) <= 3
    assert len(body["rebalance_events"]) <= 60

    too_short = client.post(
        "/api/v1/portfolio/backtest",
        json={"symbols": ids, "start_date": "2026-01-01", "end_date": "2026-01-10"},
    )
    assert too_short.status_code == 422
    assert too_short.json()["detail"]["error"]["code"] == "insufficient_common_days"

    bad_custom = client.post(
        "/api/v1/portfolio/backtest",
        json={"symbols": ids, "allocation_method": "custom_weights", "custom_weights": {}},
    )
    assert bad_custom.status_code == 422
