"""F21: market regime analysis and defensive sizing API."""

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


@pytest.mark.integration
@pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available")
def test_regime_analyze_api():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    resp = client.post(
        "/api/v1/research/regime/analyze",
        json={"symbols": ids, "trend_window": 20, "vol_window": 10, "high_vol_cash_ratio": 0.5},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["has_regime"] is True
    assert body["current_regime"] in (
        "bull_low_vol",
        "bull_high_vol",
        "bear_low_vol",
        "bear_high_vol",
    )
    assert len(body["attribution_by_regime"]) == 4
    assert sum(s["days"] for s in body["segments"]) == len(body["dates"])
    dc = body["defensive_comparison"]
    assert len(dc["raw_curve"]) == len(body["dates"])
    assert (
        dc["defensive_metrics"]["max_drawdown_pct"] <= dc["raw_metrics"]["max_drawdown_pct"] + 1e-6
    )
    assert resp.headers["cache-control"] == "no-store"

    # Insufficient for regime detection -> graceful has_regime false.
    short = client.post(
        "/api/v1/research/regime/analyze",
        json={"symbols": ids, "trend_window": 250, "vol_window": 20},
    )
    assert short.status_code == 200
    assert short.json()["has_regime"] is False
