"""F20: rebalance trade plan CSV export."""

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
def test_rebalance_plan_export_csv():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items if i["security_type"] == "stock"][:2]
    resp = client.post(
        "/api/v1/portfolio/rebalance/plan/export.csv",
        json={
            "symbols": ids,
            "cash_balance": 100000,
            "positions": [{"symbol": "=SUM(1+1)", "shares": 10}],
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.content.startswith(b"\xef\xbb\xbf")
    assert resp.headers["cache-control"] == "no-store"
    lines = resp.text.lstrip("\ufeff").splitlines()
    assert lines[0].startswith("symbol,side,shares,price,current_value")
    assert "'=SUM(1+1)" in resp.text
