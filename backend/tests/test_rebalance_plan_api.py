"""F19: portfolio rebalance trade plan API."""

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
def test_rebalance_plan_api():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    resp = client.post(
        "/api/v1/portfolio/rebalance/plan",
        json={
            "symbols": ids,
            "positions": [
                {"symbol": str(ids[0]), "shares": 500},
                {"symbol": str(ids[1]), "shares": 100},
            ],
            "cash_balance": 50000,
            "target_weights": {str(ids[0]): 0.3, str(ids[1]): 0.35, str(ids[2]): 0.35},
            "lot_size": 10,
            "drift_threshold": 0.02,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["orders"]) == 3
    assert body["summary"]["projected_cash"] >= 0
    assert "risk_comparison" in body
    assert body["risk_comparison"]["annualized_vol_after_pct"] >= 0
    assert resp.headers["cache-control"] == "no-store"

    # Solver-derived target weights.
    solved = client.post(
        "/api/v1/portfolio/rebalance/plan",
        json={"symbols": ids, "cash_balance": 100000, "allocation_method": "inverse_vol"},
    )
    assert solved.status_code == 200
    assert abs(sum(o["target_weight"] for o in solved.json()["orders"]) - 1.0) < 1e-4

    # Bad target weights -> 422.
    bad = client.post(
        "/api/v1/portfolio/rebalance/plan",
        json={"symbols": ids, "target_weights": {str(ids[0]): -1}},
    )
    assert bad.status_code == 422
