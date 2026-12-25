"""F02 analytics leaderboard & portfolio-mix CSV export integration tests."""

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


def test_leaderboard_empty_db():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    # Empty result via a tag that cannot match any watchlist item (robust to prior seeding).
    resp = client.get("/api/v1/research/analytics/leaderboard", params={"tag": "no-such-tag"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["items"] == []
    assert body["total"] == 0

    bad = client.get("/api/v1/research/analytics/leaderboard", params={"sort_by": "unknown"})
    assert bad.status_code == 422


def test_leaderboard_sorting_tag_filter_and_auth():
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    ids = [i["security_id"] for i in items[:3]]
    # Create snapshots for 3 symbols.
    for sid in ids:
        r = client.post(f"/api/v1/research/{sid}/analytics/snapshot")
        assert r.status_code == 201, r.text

    resp = client.get(
        "/api/v1/research/analytics/leaderboard",
        params={"sort_by": "trend_score", "order": "desc", "limit": 50},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] >= 3
    scores = [it["trend_score"] for it in body["items"] if it["trend_score"] is not None]
    assert scores == sorted(scores, reverse=True)
    assert body["items"][0]["code"] is not None

    asc = client.get(
        "/api/v1/research/analytics/leaderboard",
        params={"sort_by": "trend_score", "order": "asc"},
    )
    assert asc.status_code == 200
    asc_scores = [it["trend_score"] for it in asc.json()["items"] if it["trend_score"] is not None]
    assert asc_scores == sorted(asc_scores)

    # Tag filter: add a tag to one watchlist item and query by tag.
    from sqlalchemy import select

    from app.db.models import WatchlistItem

    with session_scope() as session:
        existing = session.execute(select(WatchlistItem).limit(1)).scalars().first()
        if existing is None:
            from app.db.models import Watchlist

            wl = Watchlist(name="default", is_default=True)
            session.add(wl)
            session.flush()
            existing = WatchlistItem(
                watchlist_id=wl.id,
                security_id=ids[0],
                tags_json=["focus"],
            )
            session.add(existing)
        else:
            existing.security_id = ids[0]
            existing.tags_json = ["focus"]
    tagged = client.get("/api/v1/research/analytics/leaderboard", params={"tag": "focus"})
    assert tagged.status_code == 200
    assert all(it["security_id"] == ids[0] for it in tagged.json()["items"])

    # require_auth enforcement when enabled
    try:
        import os as _os

        from app.core.config import get_settings as _gs

        _os.environ["AUTH_REQUIRED"] = "true"
        _gs.cache_clear()
        denied = client.get("/api/v1/research/analytics/leaderboard")
        assert denied.status_code == 401
    finally:
        import os as _os

        _os.environ.pop("AUTH_REQUIRED", None)
        get_settings.cache_clear()


def test_portfolio_mix_csv_export():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 20}).json()["items"]
    sid = next(i["security_id"] for i in items if i["security_type"] == "stock")
    runs = []
    for strategy, params in (
        ("MA_CROSS", {"fast_window": 3, "slow_window": 10}),
        ("MOMENTUM", {"lookback_window": 5, "threshold_pct": 1.0}),
    ):
        created = client.post(
            "/api/v1/backtest/runs",
            json={"security_id": sid, "strategy": strategy, "params": params},
        )
        assert created.status_code == 201, created.text
        runs.append((strategy, created.json()["id"]))
    resp = client.post(
        "/api/v1/backtest/portfolio-mix/export.csv",
        json={"items": [{"strategy": name, "weight": 1, "run_id": rid} for name, rid in runs]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    text = resp.content.decode("utf-8")
    assert text.startswith("\ufeff")
    lines = text.lstrip("\ufeff").splitlines()
    assert lines[0] == "section,key,value,detail"
    assert any(ln.startswith("weight,") for ln in lines)
    assert any(ln.startswith("metric,sharpe_ratio,") for ln in lines)
    assert any(ln.startswith("correlation,") for ln in lines)
