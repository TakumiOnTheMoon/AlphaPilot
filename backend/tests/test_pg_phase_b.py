"""Phase B PostgreSQL integration tests (require reachable PostgreSQL; run in CI).

Locally skipped when no PostgreSQL is configured. Never uses SQLite.
Covers: seed idempotency, watchlist create/delete, search, bars as_of guard.
"""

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


def test_seed_mock_idempotent():
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()  # idempotent: may be a no-op if another test already seeded the schema
    second = seed_mock_data()
    # Idempotency: second call writes nothing; DB holds the full 15 stocks + 3 indices
    # regardless of whether another test already seeded the shared schema.
    assert second["securities"] == 0
    assert second["bars"] == 0
    from sqlalchemy import func, select

    from app.db.models import MarketBar, SecurityMaster
    from app.db.session import session_scope

    with session_scope() as session:
        n_sec = session.execute(select(func.count()).select_from(SecurityMaster)).scalar() or 0
        n_bars = session.execute(select(func.count()).select_from(MarketBar)).scalar() or 0
    assert n_sec >= 18
    assert n_bars > 0


def test_seed_covers_120_plus_trading_days():
    from sqlalchemy import func, select

    from app.db.models import MarketBar, SecurityMaster
    from app.db.session import session_scope

    with session_scope() as session:
        sec = session.execute(
            select(SecurityMaster).where(SecurityMaster.code == "600000")
        ).scalar_one()
        n = session.execute(
            select(func.count())
            .select_from(MarketBar)
            .where(MarketBar.security_id == sec.security_id, MarketBar.source == "mock")
        ).scalar()
    assert n >= 120


def test_api_endpoints_with_pg():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)

    r = client.get("/api/v1/market/overview")
    assert r.status_code == 200
    body = r.json()
    assert body["mock_data"] is True
    assert body["universe_size"] >= 18

    s = client.get("/api/v1/securities", params={"q": "600000"})
    assert s.status_code == 200
    items = s.json()["items"]
    assert items and items[0]["code"] == "600000"
    sid = items[0]["security_id"]

    d = client.get(f"/api/v1/securities/{sid}")
    assert d.status_code == 200
    assert d.json()["latest"] is not None

    bars = client.get(f"/api/v1/securities/{sid}/bars", params={"limit": 10})
    assert bars.status_code == 200
    assert bars.json()["total"] == 10

    added = client.post("/api/v1/watchlists/items", json={"security_id": sid})
    assert added.status_code == 201
    item_id = added.json()["id"]

    wl = client.get("/api/v1/watchlists")
    assert wl.status_code == 200
    assert any(i["security_id"] == sid for w in wl.json() for i in w["items"])

    removed = client.delete(f"/api/v1/watchlists/items/{item_id}")
    assert removed.status_code == 200

    health = client.get("/api/v1/data-health")
    assert health.status_code == 200
    assert health.json()["mock_data"] is True


def test_bars_as_of_point_in_time():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"q": "600000"}).json()["items"]
    sid = items[0]["security_id"]

    full = client.get(f"/api/v1/securities/{sid}/bars", params={"limit": 1000}).json()
    assert full["total"] > 0
    # as_of far in the past -> must not include future bars (ADR-0004)
    early = client.get(
        f"/api/v1/securities/{sid}/bars",
        params={"as_of": "2026-01-01T00:00:00Z", "limit": 1000},
    ).json()
    assert early["total"] < full["total"]
    for b in early["items"]:
        assert b["business_time"] <= "2026-01-01"
