"""F28: portfolio Monte Carlo fan chart and CVaR API."""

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


def test_monte_carlo_api():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    payload = {
        "symbols": ids,
        "horizon_days": 30,
        "num_paths": 100,
        "seed": 42,
        "mode": "bootstrap",
        "include_sample_paths": True,
    }
    resp = client.post("/api/v1/portfolio/monte-carlo", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["p50_curve"]) == 31
    assert len(body["sample_paths"]) == 20
    assert body["cvar_95"] >= body["var_95"]
    assert body["seed"] == 42
    assert resp.headers["cache-control"] == "no-store"

    again = client.post("/api/v1/portfolio/monte-carlo", json=payload)
    assert again.json()["p50_curve"] == body["p50_curve"]

    too_many = client.post("/api/v1/portfolio/monte-carlo", json={**payload, "num_paths": 1001})
    assert too_many.status_code == 422
