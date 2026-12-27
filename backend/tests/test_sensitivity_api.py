"""F25: portfolio parameter sensitivity API and CSV export."""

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


def test_sensitivity_api_and_export():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:3]
    payload = {
        "symbols": ids,
        "x_param": "lookback_days",
        "x_values": [20, 40],
        "y_param": "rebalance_freq",
        "y_values": ["monthly", "quarterly"],
    }
    resp = client.post("/api/v1/portfolio/sensitivity", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["sharpe_matrix"]) == 2
    assert all(len(r) == 2 for r in body["sharpe_matrix"])
    assert len(body["cells"]) == 4
    assert abs(body["best_cell"]["sharpe"] - max(c["sharpe"] for c in body["cells"])) < 1e-6
    assert "most_robust_cell" in body
    assert resp.headers["cache-control"] == "no-store"

    csv = client.post("/api/v1/portfolio/sensitivity/export.csv", json=payload)
    assert csv.status_code == 200
    assert csv.content.startswith(b"\xef\xbb\xbf")
    assert csv.headers["cache-control"] == "no-store"
    assert csv.text.lstrip("\ufeff").splitlines()[0].startswith("x_value,y_value,total_return")

    # Grid ceiling via batch_guards.
    too_many = client.post(
        "/api/v1/portfolio/sensitivity",
        json={
            **payload,
            "x_values": [20, 30, 40, 50, 60, 70, 80],
            "y_values": ["monthly", "quarterly", "weekly", "daily", "daily", "daily"],
        },
    )
    assert too_many.status_code == 422
