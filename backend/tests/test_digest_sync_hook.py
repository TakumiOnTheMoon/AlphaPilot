"""A09: optional daily watchlist digest Telegram sync hook."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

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
    from app.services.quote_abstractions import get_alert_cooldown_store

    get_alert_cooldown_store().clear()
    get_settings.cache_clear()
    yield
    get_alert_cooldown_store().clear()
    get_settings.cache_clear()


def test_digest_hook_default_off_and_config_whitelist(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.db.session import session_scope
    from app.main import app
    from app.services.digest_sync_hook import run_post_sync_digest_hook

    assert get_settings().watchlist_digest_telegram_enabled is False

    def transport(token: str, chat_id: str, text: str) -> dict:
        return {"ok": True}

    with session_scope() as session:
        assert run_post_sync_digest_hook(session, transport=transport)["status"] == "disabled"

    client = TestClient(app)
    cfg = client.get("/api/v1/system/diagnostics/config")
    assert cfg.status_code == 200
    assert cfg.json()["watchlist_digest_telegram_enabled"] is False
    monkeypatch.setenv("WATCHLIST_DIGEST_TELEGRAM_ENABLED", "true")
    get_settings.cache_clear()
    assert (
        client.get("/api/v1/system/diagnostics/config").json()["watchlist_digest_telegram_enabled"]
        is True
    )


def test_digest_hook_enabled_daily_dedupe(monkeypatch):
    from app.core.config import get_settings
    from app.db.session import session_scope
    from app.services.digest_sync_hook import run_post_sync_digest_hook
    from app.worker.seed_mock import seed_mock_data

    seed_mock_data()
    monkeypatch.setenv("AUTO_SYNC_ENABLED", "true")
    monkeypatch.setenv("WATCHLIST_DIGEST_TELEGRAM_ENABLED", "true")
    monkeypatch.setenv("NOTIFY_TELEGRAM_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test-chat")
    get_settings.cache_clear()

    sent: list[str] = []

    def transport(token: str, chat_id: str, text: str) -> dict:
        sent.append(text)
        return {"ok": True}

    now = datetime(2026, 12, 26, 8, 0, tzinfo=UTC)
    with session_scope() as session:
        first = run_post_sync_digest_hook(session, now=now, transport=transport)
        assert first["status"] == "sent"
        assert len(sent) == 1
        assert "AlphaPilot 自选股每日巡检摘要" in sent[0]
        second = run_post_sync_digest_hook(
            session, now=now + timedelta(hours=6), transport=transport
        )
        assert second["status"] == "skipped"
        assert len(sent) == 1
        third = run_post_sync_digest_hook(session, now=now + timedelta(days=1), transport=transport)
        assert third["status"] == "sent"
        assert len(sent) == 2
