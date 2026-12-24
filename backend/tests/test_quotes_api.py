"""DB-free API tests for Phase T quote ingest / latest / disabled stream."""

from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.services.realtime_quotes import reset_quote_store


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    reset_quote_store()
    yield
    get_settings.cache_clear()
    reset_quote_store()


def test_ingest_api_auth_mode_and_latest_snapshot(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    r_disabled = client.post(
        "/api/v1/market/quotes/ingest",
        json={"quotes": [{"symbol": "600000.SH", "price": 10.5}]},
    )
    assert r_disabled.status_code == 403
    assert r_disabled.json()["detail"]["error"]["code"] == "realtime_disabled"
    assert client.get("/api/v1/market/quotes/stream").status_code == 404

    monkeypatch.setenv("REALTIME_QUOTES_MODE", "ingest")
    monkeypatch.delenv("QUOTES_INGEST_TOKEN", raising=False)
    get_settings.cache_clear()
    r_no_cfg = client.post(
        "/api/v1/market/quotes/ingest",
        json={"quotes": [{"symbol": "600000.SH", "price": 10.5}]},
        headers={"X-Ingest-Token": "anything"},
    )
    assert r_no_cfg.status_code == 503

    monkeypatch.setenv("QUOTES_INGEST_TOKEN", "ingest-secret")
    get_settings.cache_clear()
    payload = {
        "quotes": [
            {
                "symbol": "600000.SH",
                "name": "浦发银行",
                "price": 10.55,
                "change_pct": 1.25,
                "volume": 5000,
                "timestamp": "2026-12-24T10:00:00+08:00",
                "source": "pusher",
            }
        ]
    }
    assert client.post("/api/v1/market/quotes/ingest", json=payload).status_code == 403
    r_bad = client.post(
        "/api/v1/market/quotes/ingest",
        json=payload,
        headers={"X-Ingest-Token": "wrong"},
    )
    assert r_bad.status_code == 403
    assert r_bad.json()["detail"]["error"]["code"] == "invalid_ingest_token"

    r_ok = client.post(
        "/api/v1/market/quotes/ingest",
        json=payload,
        headers={"X-Ingest-Token": "ingest-secret"},
    )
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["accepted"] == 1
    assert r_ok.json()["symbols"] == ["600000.SH"]

    latest = client.get("/api/v1/market/quotes/latest", params={"symbols": "sh600000"})
    assert latest.status_code == 200
    body = latest.json()
    assert body["mode"] == "ingest" and body["count"] == 1
    assert body["items"][0]["price"] == pytest.approx(10.55)
    assert body["items"][0]["source"] == "pusher"
    assert body["quotes"] == body["items"]

    # Invalid payload and invalid stored price -> 422.
    assert client.post("/api/v1/market/quotes/ingest", json={"quotes": []}).status_code == 422
    r_invalid = client.post(
        "/api/v1/market/quotes/ingest",
        json={"quotes": [{"symbol": "bad-symbol", "price": 10.5}]},
        headers={"X-Ingest-Token": "ingest-secret"},
    )
    assert r_invalid.status_code == 422


def test_latest_works_when_disabled_and_stream_requires_mode():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    latest = client.get("/api/v1/market/quotes/latest")
    assert latest.status_code == 200
    body = latest.json()
    assert body["mode"] == "disabled" and body["count"] == 0
    assert body["items"] == []
    stream = client.get("/api/v1/market/quotes/stream")
    assert stream.status_code == 404
    assert stream.json()["detail"]["error"]["code"] == "realtime_disabled"
