"""F17: multi-asset rolling walk-forward out-of-sample optimizer validation."""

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


def _dates(n: int) -> list[str]:
    from datetime import date, timedelta

    start = date(2025, 1, 1)
    return [(start + timedelta(days=i)).isoformat() for i in range(n)]


def test_walk_forward_folds_no_overlap_and_no_lookahead():
    from app.domain.portfolio_backtest import run_portfolio_walk_forward, solve_target_weights

    n = 220
    dates = _dates(n)
    a = [100.0 * (1.0 + 0.0005 * i) for i in range(n)]
    b = [100.0 * (1.0 - 0.0004 * i) for i in range(n)]
    res = run_portfolio_walk_forward(
        dates, [a, b], ["A", "B"], train_days=90, test_days=30, allocation_method="inverse_vol"
    )
    assert res["has_walk_forward"] is True
    assert len(res["folds"]) == 4
    assert len(res["oos_dates"]) == 120
    assert len(res["oos_curve"]) == 120
    assert len(res["oos_benchmark_curve"]) == 120
    # Non-overlapping test windows.
    for prev, cur in zip(res["folds"], res["folds"][1:], strict=False):
        assert prev["test_range"]["end"] < cur["test_range"]["start"]
        assert cur["train_range"]["start"] > prev["train_range"]["start"]
        assert cur["train_range"]["end"] < cur["test_range"]["start"]
    # First fold weights solved strictly from train slice returns.
    expected = solve_target_weights(
        ["A", "B"],
        [
            [0.0, *[(a[t] - a[t - 1]) / a[t - 1] for t in range(1, 90)]],
            [0.0, *[(b[t] - b[t - 1]) / b[t - 1] for t in range(1, 90)]],
        ],
        allocation_method="inverse_vol",
    )
    assert res["folds"][0]["weights"] == pytest.approx(expected, abs=1e-5)
    # Future prices cannot alter fold-0 weights.
    b_future = list(b)
    b_future[90:] = [v * 5 for v in b_future[90:]]
    changed = run_portfolio_walk_forward(
        dates, [a, b_future], ["A", "B"], train_days=90, test_days=30
    )
    assert changed["folds"][0]["weights"] == pytest.approx(res["folds"][0]["weights"], abs=1e-6)
    assert "win_rate_vs_benchmark" in res["stability"]
    assert "weight_std_by_asset" in res["stability"]

    # Higher friction reduces OOS terminal equity.
    cheap = run_portfolio_walk_forward(
        dates, [a, b], ["A", "B"], train_days=90, test_days=30, fee_bps=0, slippage_bps=0
    )
    pricey = run_portfolio_walk_forward(
        dates, [a, b], ["A", "B"], train_days=90, test_days=30, fee_bps=80, slippage_bps=40
    )
    assert pricey["oos_curve"][-1] < cheap["oos_curve"][-1]
    assert pricey["stability"]["win_rate_vs_benchmark"] >= 0.0

    short = run_portfolio_walk_forward(dates[:100], [a[:100], b[:100]], ["A", "B"])
    assert short["has_walk_forward"] is False
    assert short["reason"] and short["folds"] == []


@pytest.mark.integration
@pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available")
def test_portfolio_walk_forward_api_and_auth():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 15}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    resp = client.post(
        "/api/v1/portfolio/walk-forward", json={"symbols": ids, "train_days": 60, "test_days": 20}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["has_walk_forward"] is True
    assert len(body["folds"]) >= 2
    bad = client.post(
        "/api/v1/portfolio/walk-forward",
        json={"symbols": ids, "allocation_method": "custom_weights"},
    )
    assert bad.status_code == 422
