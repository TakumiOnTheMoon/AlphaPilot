"""Phase T: in-memory realtime quote store, SSE fan-out and direct-mode poller."""

from __future__ import annotations

import asyncio
import hmac
import json
import math
import threading
from collections.abc import AsyncIterator, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.quote_sources import (
    HTTP_TIMEOUT_SECONDS,
    ParsedQuote,
    QuoteSourceManager,
    canonical_symbol,
    is_trading_session,
)

logger = get_logger(__name__)

_REALTIME_ALERT_LOCK = threading.Lock()
_REALTIME_ALERT_LAST: dict[tuple[int, str], datetime] = {}


def reset_realtime_alert_cooldown() -> None:
    with _REALTIME_ALERT_LOCK:
        _REALTIME_ALERT_LAST.clear()


@dataclass(frozen=True)
class LatestQuote:
    symbol: str
    code: str
    exchange: str
    price: float
    change_pct: float
    volume: float
    timestamp: str
    source: str
    name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "code": self.code,
            "exchange": self.exchange,
            "name": self.name,
            "price": self.price,
            "change_pct": self.change_pct,
            "volume": self.volume,
            "timestamp": self.timestamp,
            "source": self.source,
        }

    @classmethod
    def from_parsed(cls, quote: ParsedQuote) -> LatestQuote:
        return cls(
            symbol=quote.symbol,
            code=quote.code,
            exchange=quote.exchange,
            name=quote.name,
            price=quote.price,
            change_pct=quote.change_pct,
            volume=quote.volume,
            timestamp=quote.timestamp or datetime.now(UTC).isoformat(),
            source=quote.source,
        )


@dataclass
class _Subscription:
    loop: asyncio.AbstractEventLoop
    queue: asyncio.Queue[LatestQuote]
    symbols: set[str] | None = None


def _finite_number(value: Any, field_name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} 必须是数字") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field_name} 必须是有限数字")
    return number


def normalize_quote_payload(raw: LatestQuote | Mapping[str, Any]) -> LatestQuote:
    if isinstance(raw, LatestQuote):
        code, exchange = _normalize_symbol_parts(raw.symbol)
        source = raw.source or "ingest"
        name = raw.name
        price = raw.price
        change_pct = raw.change_pct
        volume = raw.volume
        timestamp = raw.timestamp
    else:
        symbol_raw = raw.get("symbol")
        if symbol_raw:
            code, exchange = _normalize_symbol_parts(str(symbol_raw))
        else:
            code_raw = str(raw.get("code", "")).strip()
            exchange_raw = str(raw.get("exchange", "")).strip().upper()
            if not code_raw or not exchange_raw:
                raise ValueError("报价缺少 symbol 或 code+exchange")
            code, exchange = _normalize_symbol_parts(f"{code_raw}.{exchange_raw}")
        source = str(raw.get("source") or "ingest")
        name_raw = raw.get("name")
        name = str(name_raw) if name_raw else None
        price = _finite_number(raw.get("price"), "price")
        change_raw = raw.get("change_pct", 0.0)
        change_pct = _finite_number(0.0 if change_raw is None else change_raw, "change_pct")
        volume_raw = raw.get("volume", 0.0)
        volume = _finite_number(0.0 if volume_raw is None else volume_raw, "volume")
        ts_raw = raw.get("timestamp")
        timestamp = str(ts_raw) if ts_raw else datetime.now(UTC).isoformat()
    if price <= 0:
        raise ValueError("price 必须大于 0")
    if volume < 0:
        raise ValueError("volume 不能为负")
    return LatestQuote(
        symbol=f"{code}.{exchange}",
        code=code,
        exchange=exchange,
        name=name,
        price=round(price, 4),
        change_pct=round(change_pct, 2),
        volume=round(volume, 2),
        timestamp=timestamp,
        source=source,
    )


def _normalize_symbol_parts(symbol: str) -> tuple[str, str]:
    canonical = canonical_symbol(symbol)
    code, _, exchange = canonical.partition(".")
    return code, exchange


def _offer_queue(queue: asyncio.Queue[LatestQuote], quote: LatestQuote) -> None:
    if queue.full():
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    queue.put_nowait(quote)


class LatestQuoteStore:
    """Thread-safe in-memory quote cache + asyncio subscriber fan-out (no DB writes)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._quotes: dict[str, LatestQuote] = {}
        self._subscribers: dict[int, _Subscription] = {}
        self._next_sub_id = 0

    def update_many(self, quotes: Iterable[LatestQuote | Mapping[str, Any]]) -> list[LatestQuote]:
        normalized = [normalize_quote_payload(q) for q in quotes]
        with self._lock:
            for quote in normalized:
                self._quotes[quote.symbol] = quote
        for quote in normalized:
            self._broadcast(quote)
        return normalized

    def get(self, symbol: str) -> LatestQuote | None:
        try:
            key = canonical_symbol(symbol)
        except ValueError:
            return None
        with self._lock:
            return self._quotes.get(key)

    def snapshot(self, symbols: Sequence[str] | None = None) -> list[LatestQuote]:
        with self._lock:
            if symbols is None:
                return [self._quotes[k] for k in sorted(self._quotes)]
            out: list[LatestQuote] = []
            seen: set[str] = set()
            for raw in symbols:
                try:
                    key = canonical_symbol(raw)
                except ValueError:
                    continue
                quote = self._quotes.get(key)
                if quote is not None and key not in seen:
                    out.append(quote)
                    seen.add(key)
            return out

    def subscribe(self, symbols: Sequence[str] | None = None) -> asyncio.Queue[LatestQuote]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[LatestQuote] = asyncio.Queue(maxsize=200)
        filter_symbols: set[str] | None = None
        if symbols:
            filter_symbols = set()
            for raw in symbols:
                try:
                    filter_symbols.add(canonical_symbol(raw))
                except ValueError:
                    continue
        with self._lock:
            self._next_sub_id += 1
            sub_id = self._next_sub_id
            self._subscribers[sub_id] = _Subscription(
                loop=loop, queue=queue, symbols=filter_symbols
            )
        return queue

    def unsubscribe(self, queue: asyncio.Queue[LatestQuote]) -> None:
        with self._lock:
            for sub_id, sub in list(self._subscribers.items()):
                if sub.queue is queue:
                    self._subscribers.pop(sub_id, None)

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def clear(self) -> None:
        with self._lock:
            self._quotes.clear()

    def _broadcast(self, quote: LatestQuote) -> None:
        with self._lock:
            subscribers = list(self._subscribers.values())
        for sub in subscribers:
            if sub.symbols is not None and quote.symbol not in sub.symbols:
                continue
            try:
                sub.loop.call_soon_threadsafe(_offer_queue, sub.queue, quote)
            except RuntimeError:
                # Event loop already closed (client disconnected) -> drop silently.
                continue


def format_sse(event: str, payload: Any) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {data}\n\n"


def quote_payload(quote: LatestQuote) -> dict[str, Any]:
    return quote.to_dict()


def default_quote_symbols() -> list[str]:
    """Watchlist stocks + configured core indices (fallback to stored securities)."""
    from sqlalchemy import select

    from app.db.models import SecurityMaster, WatchlistItem
    from app.db.session import session_scope
    from app.services.quote_sources import normalize_symbol

    settings = get_settings()
    symbols: list[str] = []
    with session_scope() as session:
        watch_rows = (
            session.execute(
                select(SecurityMaster)
                .join(WatchlistItem, WatchlistItem.security_id == SecurityMaster.security_id)
                .where(SecurityMaster.security_type == "stock")
                .order_by(SecurityMaster.security_id)
            )
            .scalars()
            .all()
        )
        for sec in watch_rows:
            symbol = f"{sec.code}.{sec.exchange}"
            if symbol not in symbols:
                symbols.append(symbol)
        for token in settings.akshare_sync_indices.split(","):
            token = token.strip()
            if not token:
                continue
            try:
                code, exchange = normalize_symbol(token)
            except ValueError:
                continue
            symbol = f"{code}.{exchange}"
            if symbol not in symbols:
                symbols.append(symbol)
        if not symbols:
            rows = (
                session.execute(
                    select(SecurityMaster)
                    .where(SecurityMaster.listing_status == "listed")
                    .order_by(SecurityMaster.security_id)
                    .limit(30)
                )
                .scalars()
                .all()
            )
            for sec in rows:
                symbols.append(f"{sec.code}.{sec.exchange}")
    return symbols


_SOURCE_MANAGER: QuoteSourceManager | None = None
_SOURCE_MANAGER_LOCK = threading.Lock()
_STORE: LatestQuoteStore | None = None
_STORE_LOCK = threading.Lock()


def get_quote_store() -> LatestQuoteStore:
    global _STORE
    with _STORE_LOCK:
        if _STORE is None:
            _STORE = LatestQuoteStore()
        return _STORE


def reset_quote_store() -> LatestQuoteStore:
    """Replace the singleton store (used by tests to isolate state)."""
    global _STORE
    with _STORE_LOCK:
        _STORE = LatestQuoteStore()
        return _STORE


def get_source_manager() -> QuoteSourceManager:
    global _SOURCE_MANAGER
    with _SOURCE_MANAGER_LOCK:
        if _SOURCE_MANAGER is None:
            _SOURCE_MANAGER = QuoteSourceManager()
        return _SOURCE_MANAGER


def reset_source_manager() -> QuoteSourceManager:
    global _SOURCE_MANAGER
    with _SOURCE_MANAGER_LOCK:
        _SOURCE_MANAGER = QuoteSourceManager()
        return _SOURCE_MANAGER


def verify_ingest_token(provided: str | None, expected: str) -> bool:
    """Constant-time (hmac.compare_digest) token comparison."""
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def _quote_alert_message(
    rule_type: str, params: Mapping[str, Any], quote: LatestQuote
) -> str | None:
    if rule_type == "PRICE_ABOVE":
        threshold = float(params.get("threshold", 0.0))
        if threshold > 0 and quote.price > threshold:
            return (
                f"实时价格上破：{quote.symbol} 现价 {quote.price:.2f} "
                f"> 阈值 {threshold:.2f}（{quote.source}）"
            )
    elif rule_type == "PRICE_BELOW":
        threshold = float(params.get("threshold", 0.0))
        if threshold > 0 and quote.price < threshold:
            return (
                f"实时价格下破：{quote.symbol} 现价 {quote.price:.2f} "
                f"< 阈值 {threshold:.2f}（{quote.source}）"
            )
    elif rule_type == "PCT_CHANGE_ABOVE":
        threshold_pct = float(params.get("threshold_pct", 0.0))
        if threshold_pct > 0 and quote.change_pct >= threshold_pct:
            return (
                f"实时涨跌幅达到 {quote.change_pct:+.2f}% "
                f"≥ 阈值 {threshold_pct:.2f}%（{quote.symbol}，{quote.source}）"
            )
    return None


def evaluate_realtime_quote_alerts(
    quotes: Sequence[LatestQuote], *, now: datetime | None = None
) -> int:
    """Price/pct rules check on quote updates (memory cooldown + in-app alert_events)."""
    if not quotes:
        return 0
    moment = now or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)

    from sqlalchemy import select

    from app.db.enums import AlertRuleType
    from app.db.models import AlertEvent, AlertRule, SecurityMaster
    from app.db.session import session_scope
    from app.services.notifications import notify_alert_triggered

    price_types = (
        AlertRuleType.PRICE_ABOVE.value,
        AlertRuleType.PRICE_BELOW.value,
        AlertRuleType.PCT_CHANGE_ABOVE.value,
    )
    created: list[tuple[AlertRule, LatestQuote]] = []
    with session_scope() as session:
        rules = (
            session.execute(
                select(AlertRule)
                .where(AlertRule.enabled.is_(True), AlertRule.rule_type.in_(price_types))
                .order_by(AlertRule.id)
            )
            .scalars()
            .all()
        )
        if not rules:
            return 0
        security_ids = sorted({int(r.security_id) for r in rules if r.security_id is not None})
        securities = {
            int(s.security_id): s
            for s in session.execute(
                select(SecurityMaster).where(SecurityMaster.security_id.in_(security_ids))
            )
            .scalars()
            .all()
        }

        pending: list[tuple[AlertRule, LatestQuote, str, str, dict[str, Any]]] = []
        for rule in rules:
            sec = securities.get(int(rule.security_id or 0))
            if sec is None:
                continue
            params = rule.params or {}
            for quote in quotes:
                if quote.code != sec.code or quote.exchange != sec.exchange:
                    continue
                key = (int(rule.id), quote.symbol)
                with _REALTIME_ALERT_LOCK:
                    last = _REALTIME_ALERT_LAST.get(key)
                    if (
                        last is not None
                        and rule.cooldown_minutes > 0
                        and (moment - last).total_seconds() < int(rule.cooldown_minutes) * 60
                    ):
                        continue
                hit = _quote_alert_message(rule.rule_type, params, quote)
                if hit is None:
                    continue
                bucket = moment.strftime("%Y%m%dT%H%M")
                idem = f"realtime:{rule.id}:{quote.symbol}:{bucket}"
                evidence = {
                    "table": "market_quotes_realtime",
                    "record_id": 0,
                    "source": quote.source,
                    "revision": 0,
                    "business_time": moment.date().isoformat(),
                    "disclosed_at": moment.isoformat(),
                    "captured_at": moment.isoformat(),
                    "quality_status": "ok",
                    "field": "change_pct"
                    if rule.rule_type == AlertRuleType.PCT_CHANGE_ABOVE.value
                    else "price",
                }
                pending.append((rule, quote, hit, idem, evidence))
        if not pending:
            return 0
        keys = [item[3] for item in pending]
        existing_keys = set(
            session.execute(
                select(AlertEvent.idempotency_key).where(AlertEvent.idempotency_key.in_(keys))
            )
            .scalars()
            .all()
        )
        for rule, quote, message, idem, evidence in pending:
            if idem in existing_keys:
                continue
            session.add(
                AlertEvent(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    security_id=rule.security_id,
                    triggered_at=moment,
                    business_time=moment.date(),
                    disclosed_at=moment,
                    idempotency_key=idem,
                    message=message + "（实时报价，仅研究辅助）",
                    evidence_refs=[evidence],
                    channel="telegram" if get_settings().notify_telegram_enabled else "in_app",
                    is_read=False,
                )
            )
            rule.last_triggered_at = moment
            existing_keys.add(idem)
            with _REALTIME_ALERT_LOCK:
                _REALTIME_ALERT_LAST[(int(rule.id), quote.symbol)] = moment
            created.append((rule, quote))
        if not created:
            return 0
    for rule, quote in created:
        notify_alert_triggered(rule, quote, now=moment)
    return len(created)


def evaluate_realtime_quote_alerts_safely(
    quotes: Sequence[LatestQuote], *, now: datetime | None = None
) -> int:
    try:
        return evaluate_realtime_quote_alerts(quotes, now=now)
    except Exception as exc:  # noqa: BLE001 - realtime path must never crash on alert errors
        logger.warning("realtime quote alert evaluation failed: %s", type(exc).__name__)
        return 0


def poll_realtime_once(
    store: LatestQuoteStore | None = None,
    *,
    symbols: Sequence[str] | None = None,
    manager: QuoteSourceManager | None = None,
    now: datetime | None = None,
    timeout: float = HTTP_TIMEOUT_SECONDS,
) -> int:
    """Direct mode: fetch batch quotes for trading session only and publish to store."""
    settings = get_settings()
    if settings.realtime_quotes_mode != "direct":
        return 0
    if not is_trading_session(now):
        return 0
    target_store = store or get_quote_store()
    source_manager = manager or get_source_manager()
    targets = list(symbols) if symbols is not None else default_quote_symbols()
    if not targets:
        return 0
    parsed, source = source_manager.fetch(targets, timeout=timeout)
    if not parsed:
        logger.warning("direct quote poll returned no data (source=%s)", source)
        return 0
    quotes = [LatestQuote.from_parsed(q) for q in parsed.values()]
    target_store.update_many(quotes)
    evaluate_realtime_quote_alerts_safely(quotes)
    return len(quotes)


async def quote_event_stream(
    store: LatestQuoteStore, symbols: Sequence[str] | None = None
) -> AsyncIterator[str]:
    """SSE generator: initial snapshot + live quote events + 15s keep-alive comments."""
    queue = store.subscribe(symbols)
    try:
        snapshot = [quote_payload(q) for q in store.snapshot(symbols)]
        yield format_sse("snapshot", {"quotes": snapshot})
        while True:
            try:
                quote = await asyncio.wait_for(queue.get(), timeout=15.0)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            yield format_sse("quote", quote_payload(quote))
    finally:
        store.unsubscribe(queue)


async def direct_poll_loop(
    store: LatestQuoteStore | None = None,
    *,
    interval_seconds: float | None = None,
) -> None:
    """Lightweight async loop for direct mode; cancelled gracefully on shutdown."""
    settings = get_settings()
    interval = float(interval_seconds or settings.realtime_poll_interval_seconds)
    target_store = store or get_quote_store()
    while True:
        try:
            await asyncio.to_thread(poll_realtime_once, target_store)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - background poll must not crash app
            logger.warning("direct quote loop iteration failed: %s", exc)
        await asyncio.sleep(max(0.05, interval))
