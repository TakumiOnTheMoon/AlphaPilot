"""F04 alert dry-run preview: read-only, zero side effects, accurate hit detection."""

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


def test_dry_run_zero_side_effects_and_hit_detection():
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select

    from app.db.models import AlertEvent, AlertRule
    from app.db.session import session_scope
    from app.main import app
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    items = client.get("/api/v1/securities", params={"limit": 10}).json()["items"]
    sid = items[0]["security_id"]
    price = float(items[0]["latest_close"] or 0)
    assert price > 0

    # Create a PRICE_ABOVE rule well below current price -> should hit.
    with session_scope() as session:
        session.add(
            AlertRule(
                name="dry-run-price-below",
                security_id=sid,
                rule_type="PRICE_ABOVE",
                params={"threshold": price * 0.5},
                enabled=True,
                cooldown_minutes=60,
            )
        )
    with session_scope() as session:
        before_events = session.execute(select(func.count()).select_from(AlertEvent)).scalar() or 0
        rule = session.execute(
            select(AlertRule).where(AlertRule.name == "dry-run-price-below")
        ).scalar_one()
        before_last = rule.last_triggered_at

    resp = client.post("/api/v1/research/alerts/dry-run", json={"symbols": [sid]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["would_trigger"] >= 1
    assert any(it["rule_name"] == "dry-run-price-below" for it in body["items"])
    hit = next(it for it in body["items"] if it["rule_name"] == "dry-run-price-below")
    assert hit["in_cooldown"] is False
    assert hit["current_price"] is not None
    assert hit["message"]

    with session_scope() as session:
        after_events = session.execute(select(func.count()).select_from(AlertEvent)).scalar() or 0
        rule = session.execute(
            select(AlertRule).where(AlertRule.name == "dry-run-price-below")
        ).scalar_one()
        assert after_events == before_events
        assert rule.last_triggered_at == before_last


def test_dry_run_empty_tag_and_require_auth():
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import app

    client = TestClient(app)
    empty = client.post("/api/v1/research/alerts/dry-run", json={"tag": "no-such-tag"})
    assert empty.status_code == 200, empty.text
    assert empty.json()["items"] == []

    import os

    os.environ["AUTH_REQUIRED"] = "true"
    get_settings.cache_clear()
    try:
        assert client.post("/api/v1/research/alerts/dry-run", json={}).status_code == 401
    finally:
        os.environ.pop("AUTH_REQUIRED", None)
        get_settings.cache_clear()
