"""A07: signal TTL cache, explicit execution_mode and Cache-Control alignment."""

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
    from app.services.signal_cache import clear_signal_cache

    clear_signal_cache()
    get_settings.cache_clear()
    yield
    clear_signal_cache()
    get_settings.cache_clear()


def test_signal_cache_ttl_expiry_clear_and_mode_isolation():
    from app.services.signal_cache import (
        clear_signal_cache,
        get_cached_signal,
        set_cached_signal,
        signal_cache_key,
    )

    k1 = signal_cache_key("latest", ["1"], "stateless")
    k2 = signal_cache_key("latest", ["1"], "stateful_event")
    assert k1 != k2
    assert get_cached_signal(k1) is None

    set_cached_signal(k1, {"mode": "stateless"}, ttl_seconds=30.0)
    set_cached_signal(k2, {"mode": "stateful_event"}, ttl_seconds=30.0)
    assert get_cached_signal(k1) == {"mode": "stateless"}
    assert get_cached_signal(k2) == {"mode": "stateful_event"}

    # Expired entry is evicted on read.
    set_cached_signal(k1, {"mode": "stale"}, ttl_seconds=0.0)
    assert get_cached_signal(k1, ttl_seconds=0.0) is None
    clear_signal_cache()
    assert get_cached_signal(k2) is None


def test_signal_endpoints_cache_headers_and_cache_hit(monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import research
    from app.main import app
    from app.services.signal_cache import clear_signal_cache
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    client = TestClient(app)
    sid = client.get("/api/v1/securities", params={"limit": 1}).json()["items"][0]["security_id"]

    calls = {"n": 0}
    original = research._trusted_analytics_bars

    def counted(db, security_id):
        calls["n"] += 1
        return original(db, security_id)

    monkeypatch.setattr(research, "_trusted_analytics_bars", counted)

    first = client.get(f"/api/v1/research/{sid}/signals/latest")
    assert first.status_code == 200
    assert first.headers["cache-control"] == "private, max-age=15"
    body = first.json()
    assert body["execution_mode"] == "stateless"
    assert "无状态" in body["methodology_note"]
    assert calls["n"] == 1
    second = client.get(f"/api/v1/research/{sid}/signals/latest")
    assert second.status_code == 200
    assert calls["n"] == 1  # served from cache

    stateful = client.get(
        f"/api/v1/research/{sid}/signals/latest", params={"execution_mode": "stateful_event"}
    )
    assert stateful.status_code == 200
    assert stateful.json()["execution_mode"] == "stateful_event"
    assert "严格状态机" in stateful.json()["methodology_note"]
    assert calls["n"] == 2  # separate key

    csv_resp = client.post("/api/v1/research/signals/matrix/export.csv", json={"symbols": [sid]})
    assert csv_resp.status_code == 200
    assert csv_resp.headers["cache-control"] == "no-store"

    # Matrix JSON endpoint also uses cached computation.
    m1 = client.post("/api/v1/research/signals/matrix", json={"symbols": [sid]})
    assert m1.status_code == 200
    calls_after_first = calls["n"]
    m2 = client.post("/api/v1/research/signals/matrix", json={"symbols": [sid]})
    assert m2.status_code == 200
    assert calls["n"] == calls_after_first
    clear_signal_cache()
    client.post("/api/v1/research/signals/matrix", json={"symbols": [sid]})
    assert calls["n"] == calls_after_first + 1
