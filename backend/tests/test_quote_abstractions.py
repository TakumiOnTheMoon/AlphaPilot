"""DB-free tests for Phase W Stage 3 cooldown + quote broadcast abstractions."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from app.services.quote_abstractions import (
    AlertCooldownStore,
    InMemoryCooldownStore,
    InMemoryQuoteBroadcaster,
    QuoteBroadcaster,
    get_alert_cooldown_store,
    get_quote_broadcaster,
    set_alert_cooldown_store,
    set_quote_broadcaster,
)
from app.services.realtime_quotes import LatestQuote, LatestQuoteStore


def test_protocol_conformance():
    assert isinstance(InMemoryCooldownStore(), AlertCooldownStore)
    assert isinstance(InMemoryQuoteBroadcaster(), QuoteBroadcaster)


def test_cooldown_store_semantics_and_reset():
    store = InMemoryCooldownStore()
    now = datetime(2026, 12, 25, 2, 0, tzinfo=UTC)
    key = (1, "600000.SH")
    assert store.last_fired(key) is None
    assert store.is_cooling_down(key, now, 300) is False
    store.mark(key, now)
    assert store.is_cooling_down(key, now + timedelta(seconds=60), 300) is True
    assert store.is_cooling_down(key, now + timedelta(seconds=301), 300) is False
    # zero / negative cooldown never blocks
    assert store.is_cooling_down(key, now, 0) is False
    store.clear()
    assert store.last_fired(key) is None


def test_cooldown_store_thread_safe_mark_and_check():
    store = InMemoryCooldownStore()
    now = datetime(2026, 12, 25, 2, 0, tzinfo=UTC)
    keys = [(i, "600000.SH") for i in range(50)]

    def _work(k: tuple[int, str]) -> None:
        store.mark(k, now)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_work, keys))
    assert len(store.snapshot()) == 50
    for k in keys:
        assert store.is_cooling_down(k, now + timedelta(seconds=1), 300) is True


def test_broadcaster_fan_out_and_filter():
    async def _run() -> None:
        broadcaster = InMemoryQuoteBroadcaster()
        q_all = broadcaster.subscribe(None)
        q_filtered = broadcaster.subscribe(["600000.SH"])
        assert broadcaster.subscriber_count == 2
        quote_a = LatestQuote(
            symbol="600000.SH",
            code="600000",
            exchange="SH",
            price=10.0,
            change_pct=1.0,
            volume=100,
            timestamp="2026-12-25T02:00:00+00:00",
            source="mock",
        )
        quote_b = LatestQuote(
            symbol="000001.SZ",
            code="000001",
            exchange="SZ",
            price=12.0,
            change_pct=-1.0,
            volume=200,
            timestamp="2026-12-25T02:00:00+00:00",
            source="mock",
        )
        broadcaster.broadcast(quote_a)
        broadcaster.broadcast(quote_b)
        await asyncio.sleep(0)
        # Unfiltered subscriber receives both, filtered only 600000.SH.
        got_all = [q_all.get_nowait().symbol for _ in range(q_all.qsize())]
        got_filtered = [q_filtered.get_nowait().symbol for _ in range(q_filtered.qsize())]
        assert got_all == ["600000.SH", "000001.SZ"]
        assert got_filtered == ["600000.SH"]
        broadcaster.unsubscribe(q_filtered)
        assert broadcaster.subscriber_count == 1

    asyncio.run(_run())


def test_store_uses_injected_broadcaster():
    custom = InMemoryQuoteBroadcaster()
    store = LatestQuoteStore(broadcaster=custom)
    assert store.subscriber_count == 0
    store.update_many([{"symbol": "sh600000", "price": 10.5, "change_pct": 1.2, "volume": 100}])
    assert store.get("600000").price == pytest.approx(10.5)


def test_swappable_singletons():
    original_cooldown = get_alert_cooldown_store()
    original_broadcaster = get_quote_broadcaster()
    try:
        new_store = InMemoryCooldownStore()
        new_broadcaster = InMemoryQuoteBroadcaster()
        set_alert_cooldown_store(new_store)
        set_quote_broadcaster(new_broadcaster)
        assert get_alert_cooldown_store() is new_store
        assert get_quote_broadcaster() is new_broadcaster
    finally:
        set_alert_cooldown_store(original_cooldown)
        set_quote_broadcaster(original_broadcaster)
