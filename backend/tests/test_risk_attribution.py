"""F12: portfolio risk attribution, monthly returns and Top 3 drawdowns."""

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


def test_monthly_returns_contributions_and_drawdowns():
    from app.domain.risk_attribution import (
        build_monthly_returns,
        compute_risk_attribution,
    )

    dates = [
        "2026-01-01",
        "2026-01-15",
        "2026-02-15",
        "2026-04-15",
    ]
    curve = [100.0, 110.0, 99.0, 121.0]
    monthly = build_monthly_returns(dates, curve)
    assert monthly.years == [2026]
    assert monthly.matrix[0][0] == 10.0  # Jan
    assert monthly.matrix[0][1] == -10.0  # Feb
    assert monthly.matrix[0][2] is None  # Mar missing
    assert monthly.matrix[0][3] == pytest.approx(22.22, abs=0.01)  # Apr

    attribution = compute_risk_attribution(
        dates,
        [100.0, 105.0, 99.5, 110.5],
        {"A": [100.0, 110.0, 99.0, 121.0], "B": [100.0, 100.0, 100.0, 100.0]},
        {"A": 0.5, "B": 0.5},
    )
    assert attribution.blended_total_return_pct == 10.5
    assert attribution.total_contribution_pct == pytest.approx(10.5, abs=0.05)
    assert len(attribution.top_drawdowns) <= 3
    assert all("status" in ep for ep in attribution.top_drawdowns)


def test_blend_attribution_api():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    sid = client.get("/api/v1/securities", params={"limit": 1}).json()["items"][0]["security_id"]
    resp = client.post(
        "/api/v1/backtest/blend-strategies/attribution",
        json={"symbol": sid, "weights": {"MA_CROSS": 1.0, "MOMENTUM": 2.0}},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["symbol"] == sid
    assert len(body["top_drawdowns"]) <= 3
    assert len(body["monthly"]["years"]) >= 1
    assert len(body["monthly"]["matrix"]) == len(body["monthly"]["years"])
    assert all(len(row) == 12 for row in body["monthly"]["matrix"])
    assert len(body["contributions"]) == 2
    assert abs(body["total_contribution_pct"] - body["blended_total_return_pct"]) < 0.1
    assert "不构成投资建议" in body["notice"]

    bad = client.post(
        "/api/v1/backtest/blend-strategies/attribution",
        json={"symbol": sid, "weights": {"MA_CROSS": 0.0, "MOMENTUM": 0.0}},
    )
    assert bad.status_code == 422
