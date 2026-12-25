"""Phase X PostgreSQL integration: PostgresCooldownStore (alert_cooldowns) semantics."""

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

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _store():
    from app.services.quote_abstractions import PostgresCooldownStore

    return PostgresCooldownStore()


def test_cooldown_blocks_repeat_then_expires():
    store = _store()
    store.clear()
    key = ("rule", "600000.SH")
    now = datetime(2026, 12, 25, 2, 0, tzinfo=UTC)

    # First acquire wins the slot.
    assert store.try_acquire(key, now, 300) is True
    # Repeat within cooldown is blocked.
    assert store.try_acquire(key, now + timedelta(seconds=60), 300) is False
    assert store.is_cooling_down(key, now + timedelta(seconds=60), 300) is True

    # After expiry the slot can be re-acquired and expiry is refreshed.
    later = now + timedelta(seconds=301)
    assert store.try_acquire(key, later, 300) is True
    assert store.is_cooling_down(key, later + timedelta(seconds=10), 300) is True
    # Still blocked within the refreshed window.
    assert store.try_acquire(key, later + timedelta(seconds=10), 300) is False


def test_two_store_instances_share_db_state_no_duplicate():
    a = _store()
    b = _store()
    a.clear()
    key = ("rule2", "000001.SZ")
    now = datetime(2026, 12, 25, 3, 0, tzinfo=UTC)

    # Instance A wins; instance B (separate store, same DB) is blocked.
    assert a.try_acquire(key, now, 600) is True
    assert b.try_acquire(key, now + timedelta(seconds=1), 600) is False
    assert b.is_cooling_down(key, now + timedelta(seconds=1), 600) is True


def test_cleanup_expired_removes_only_expired():
    from sqlalchemy import func, select

    from app.db.models import AlertCooldown
    from app.db.session import session_scope

    store = _store()
    store.clear()
    now = datetime(2026, 12, 25, 4, 0, tzinfo=UTC)
    expired_key = ("expired", "A")
    live_key = ("live", "B")

    # Create one expired row and one live row.
    assert store.try_acquire(expired_key, now - timedelta(hours=2), 60) is True  # expired
    assert store.try_acquire(live_key, now, 3600) is True  # still live

    removed = store.cleanup_expired(now)
    assert removed >= 1

    with session_scope() as session:
        keys = set(session.execute(select(AlertCooldown.alert_key)).scalars().all())
        remaining_expired = session.execute(
            select(func.count())
            .select_from(AlertCooldown)
            .where(AlertCooldown.alert_key == "expired|A")
        ).scalar()
    assert "live|B" in keys
    assert remaining_expired == 0


def test_configure_cooldown_backend_selects_store(monkeypatch):
    from app.core.config import get_settings
    from app.services.quote_abstractions import (
        InMemoryCooldownStore,
        PostgresCooldownStore,
        configure_cooldown_backend,
        get_alert_cooldown_store,
        set_alert_cooldown_store,
    )

    original = get_alert_cooldown_store()
    try:
        monkeypatch.setenv("ALERT_COOLDOWN_BACKEND", "db")
        get_settings.cache_clear()
        store = configure_cooldown_backend(get_settings())
        assert isinstance(store, PostgresCooldownStore)
        assert get_alert_cooldown_store() is store

        monkeypatch.setenv("ALERT_COOLDOWN_BACKEND", "memory")
        get_settings.cache_clear()
        mem = configure_cooldown_backend(get_settings())
        assert isinstance(mem, InMemoryCooldownStore)
    finally:
        set_alert_cooldown_store(original)
        get_settings.cache_clear()
