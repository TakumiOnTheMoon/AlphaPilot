"""F06: analytics leaderboard CSV export & latest 5-strategy signal summary."""

from __future__ import annotations

import os
from datetime import date, timedelta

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


def _bars(count: int, *, trend: float = 0.5):
    from app.domain.latest_signals import SignalBar

    base = date(2026, 1, 1)
    return [
        SignalBar(
            trade_date=(base + timedelta(days=i)).isoformat(),
            close=round(100.0 + trend * i, 2),
            high=round(101.0 + trend * i, 2),
            low=round(99.0 + trend * i, 2),
        )
        for i in range(count)
    ]


def test_compute_latest_signals_all_five_and_insufficient_data():
    from app.domain.latest_signals import SIGNAL_ORDER, compute_latest_signals

    full = compute_latest_signals("1", _bars(40))
    assert [i.strategy for i in full.items] == list(SIGNAL_ORDER)
    assert all(i.status in ("long", "flat") for i in full.items)
    assert all(i.target_exposure in (0, 1) for i in full.items)
    assert all(i.description and "目标" in i.description for i in full.items)
    assert full.as_of_date == (date(2026, 1, 1) + timedelta(days=39)).isoformat()

    short = compute_latest_signals("1", _bars(5))
    assert len(short.items) == 5
    assert all(i.status == "insufficient_data" for i in short.items)
    assert all(i.target_exposure is None for i in short.items)
    assert all("可信日线不足" in i.description for i in short.items)


def test_leaderboard_export_csv_format_and_injection_guard():
    from fastapi.testclient import TestClient

    from app.db.models import SecurityMaster
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 3}).json()["items"]
    sid = items[0]["security_id"]
    assert client.post(f"/api/v1/research/{sid}/analytics/snapshot").status_code == 201

    resp = client.get("/api/v1/research/analytics/leaderboard/export.csv")
    assert resp.status_code == 200, resp.text
    assert resp.content.startswith(b"\xef\xbb\xbf")
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert "attachment;" in resp.headers["content-disposition"]
    header, *lines = resp.text.lstrip("\ufeff").splitlines()
    assert "symbol" in header and "trend_score" in header
    assert str(sid) in {line.split(",")[0] for line in lines}

    # Formula injection guard on a hostile name in the leaderboard.
    with session_scope() as session:
        sec = session.get(SecurityMaster, sid)
        assert sec is not None
        original_name = sec.name
        sec.name = '=HYPERLINK("http://evil")'
    try:
        assert (
            client.post(
                "/api/v1/watchlists/items", json={"security_id": sid, "tags": ["f06attack"]}
            ).status_code
            == 201
        )
        hostile_csv = client.get(
            "/api/v1/research/analytics/leaderboard/export.csv",
            params={"tag": "f06attack"},
        )
        assert hostile_csv.status_code == 200
        assert "'=HYPERLINK" in hostile_csv.text
        assert '"=HYPERLINK' not in hostile_csv.text
        # Invalid sort_by is rejected with structured 422 before export.
        bad = client.get(
            "/api/v1/research/analytics/leaderboard/export.csv",
            params={"sort_by": "unknown"},
        )
        assert bad.status_code == 422
    finally:
        with session_scope() as session:
            sec = session.get(SecurityMaster, sid)
            if sec is not None:
                sec.name = original_name


def test_latest_signals_api_and_insufficient_data():
    from fastapi.testclient import TestClient

    from app.db.models import SecurityMaster
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    sid = client.get("/api/v1/securities", params={"limit": 1}).json()["items"][0]["security_id"]
    resp = client.get(f"/api/v1/research/{sid}/signals/latest")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["symbol"] == str(sid)
    assert body["as_of_date"] is not None
    assert len(body["items"]) == 5
    assert {i["strategy"] for i in body["items"]} == {
        "MA_CROSS",
        "MOMENTUM",
        "bollinger_reversion",
        "turtle_breakout",
        "rsi_reversion",
    }
    assert all(i["status"] in ("long", "flat", "insufficient_data") for i in body["items"])
    assert all(i["description"] for i in body["items"])

    # Fresh symbol with no bars -> all insufficient_data, never 500.
    with session_scope() as session:
        sparse = SecurityMaster(
            code="F06SPARSE",
            exchange="SSE",
            name="Sparse",
            security_type="stock",
            listing_status="active",
            source="mock",
        )
        session.add(sparse)
        session.flush()
        sparse_id = sparse.security_id
    try:
        empty = client.get(f"/api/v1/research/{sparse_id}/signals/latest")
        assert empty.status_code == 200
        assert len(empty.json()["items"]) == 5
        assert all(i["status"] == "insufficient_data" for i in empty.json()["items"])
    finally:
        with session_scope() as session:
            sec = session.get(SecurityMaster, sparse_id)
            if sec is not None:
                session.delete(sec)

    assert client.get("/api/v1/research/999999/signals/latest").status_code == 404
