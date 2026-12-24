"""DB-free tests for Phase T quote store, SSE fan-out and direct poller."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from app.core.config import get_settings
from app.services.quote_sources import ParsedQuote
from app.services.realtime_quotes import (
    LatestQuoteStore,
    format_sse,
    poll_realtime_once,
    quote_event_stream,
    reset_quote_store,
    verify_ingest_token,
)

SH_TRADING = datetime(2026, 12, 24, 2, 0, tzinfo=UTC)  # 10:00 Asia/Shanghai
SH_CLOSED = datetime(2026, 12, 26, 2, 0, tzinfo=UTC)  # Saturday


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    reset_quote_store()
    yield
    get_settings.cache_clear()
    reset_quote_store()


def test_verify_ingest_token_constant_time_semantics():
    assert verify_ingest_token("s3cret", "s3cret") is True
    assert verify_ingest_token("wrong", "s3cret") is False
    assert verify_ingest_token(None, "s3cret") is False
    assert verify_ingest_token("", "") is False
    assert verify_ingest_token("anything", "") is False


def test_store_update_snapshot_and_atomic_validation():
    store = LatestQuoteStore()
    saved = store.update_many(
        [
            {"symbol": "sh600000", "price": 10.5, "change_pct": 1.2, "volume": 100},
            {"symbol": "000001.SZ", "price": 12.0, "change_pct": -0.5, "volume": 200},
        ]
    )
    assert [q.symbol for q in saved] == ["600000.SH", "000001.SZ"]
    assert store.get("600000").price == pytest.approx(10.5)
    assert [q.symbol for q in store.snapshot(["000001.SZ", "600000.SH"])] == [
        "000001.SZ",
        "600000.SH",
    ]
    with pytest.raises(ValueError):
        store.update_many(
            [
                {"symbol": "600036.SH", "price": 30},
                {"symbol": "601318.SH", "price": -1},
            ]
        )
    assert store.get("600036.SH") is None  # atomic: nothing applied


def test_store_thread_safe_updates():
    store = LatestQuoteStore()

    def worker(index: int) -> None:
        store.update_many([{"symbol": f"{600000 + index}.SH", "price": 10 + index}])

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(40)))
    assert len(store.snapshot()) == 40


def test_sse_stream_snapshot_quote_and_cleanup():
    async def scenario() -> None:
        store = LatestQuoteStore()
        store.update_many([{"symbol": "600000.SH", "price": 10.0, "change_pct": 0.0}])
        gen = quote_event_stream(store, ["600000.SH"])
        first = await anext(gen)
        assert store.subscriber_count == 1
        assert first.startswith("event: snapshot\ndata: ")
        assert '"symbol":"600000.SH"' in first and first.endswith("\n\n")

        store.update_many([{"symbol": "000001.SZ", "price": 12.0}])  # filtered out
        store.update_many([{"symbol": "600000.SH", "price": 10.8, "change_pct": 8.0}])
        event = await asyncio.wait_for(anext(gen), timeout=2.0)
        assert event.startswith("event: quote\ndata: ")
        assert '"price":10.8' in event and '"change_pct":8.0' in event
        await gen.aclose()
        assert store.subscriber_count == 0

    asyncio.run(scenario())


def test_format_sse_and_subscriber_queue_cleanup():
    text = format_sse("quote", {"symbol": "600000.SH", "price": 10.5})
    assert text == 'event: quote\ndata: {"symbol":"600000.SH","price":10.5}\n\n'

    async def scenario() -> None:
        store = LatestQuoteStore()
        q1 = store.subscribe(["600000.SH"])
        q2 = store.subscribe(None)
        assert store.subscriber_count == 2
        store.update_many([{"symbol": "600000.SH", "price": 10.1}])
        await asyncio.sleep(0)
        assert q1.qsize() == 1 and q2.qsize() == 1
        store.unsubscribe(q1)
        store.unsubscribe(q2)
        assert store.subscriber_count == 0

    asyncio.run(scenario())


def test_poll_realtime_once_respects_mode_and_session(monkeypatch):
    parsed = ParsedQuote(
        symbol="600000.SH",
        code="600000",
        exchange="SH",
        name="浦发银行",
        price=10.5,
        change_pct=1.0,
        volume=1000,
        timestamp="2026-12-24T10:00:00+08:00",
        source="tencent",
    )

    class FakeManager:
        def __init__(self) -> None:
            self.calls = 0

        def fetch(self, symbols, *, timeout=5.0):  # noqa: ANN001
            self.calls += 1
            return {"600000.SH": parsed}, "tencent"

    store = LatestQuoteStore()
    manager = FakeManager()
    assert poll_realtime_once(store, symbols=["600000.SH"], manager=manager, now=SH_TRADING) == 0
    assert manager.calls == 0

    monkeypatch.setenv("REALTIME_QUOTES_MODE", "direct")
    get_settings.cache_clear()
    assert poll_realtime_once(store, symbols=["600000.SH"], manager=manager, now=SH_CLOSED) == 0
    assert manager.calls == 0
    assert poll_realtime_once(store, symbols=["600000.SH"], manager=manager, now=SH_TRADING) == 1
    assert manager.calls == 1
    assert store.get("600000.SH").price == pytest.approx(10.5)
