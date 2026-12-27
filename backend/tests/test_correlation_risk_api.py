"""F22: cross-asset correlation matrix and risk parity API."""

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
def test_correlation_risk_api():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    resp = client.post(
        "/api/v1/portfolio/correlation-risk",
        json={"symbols": ids, "window": 60, "allocation_method": "erc"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["window"] == 60
    assert len(body["correlation_matrix"]) == 3
    assert abs(sum(body["weights"].values()) - 1.0) < 1e-4
    assert abs(sum(x["rc_pct"] for x in body["risk_contributions"]) - 1.0) < 1e-3
    assert body["portfolio_volatility"] > 0
    assert body["diversification_ratio"] >= 0.99
    assert resp.headers["cache-control"] == "no-store"

    bad = client.post(
        "/api/v1/portfolio/correlation-risk",
        json={"symbols": ids, "window": 45, "allocation_method": "erc"},
    )
    assert bad.status_code == 422
