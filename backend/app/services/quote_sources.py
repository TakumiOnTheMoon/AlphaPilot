"""Phase T: Tencent (primary) + Sina (fallback) quote parsing and trading-session rules."""

from __future__ import annotations

import math
import re
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
TENCENT_QUOTE_URL = "https://qt.gtimg.cn/q="
SINA_QUOTE_URL = "https://hq.sinajs.cn/list="
SINA_HEADERS = {"Referer": "https://finance.sina.com.cn"}
DEFAULT_HEADERS = {
    "User-Agent": "AlphaPilot/1.0 (personal research; offline-friendly)",
    "Accept": "*/*",
}
HTTP_TIMEOUT_SECONDS = 5.0
SOURCE_FAILURE_THRESHOLD = 3
TRADING_WINDOWS: tuple[tuple[time, time], ...] = (
    (time(9, 15), time(11, 30)),
    (time(13, 0), time(15, 5)),
)

_TENCENT_RE = re.compile(r'v_([a-z]{2})(\d{6})="([^"]*)"', re.IGNORECASE)
_SINA_RE = re.compile(r'var\s+hq_str_([a-z]{2})(\d{6})="([^"]*)"', re.IGNORECASE)
_EXCHANGE_PREFIX = {"SH": "sh", "SZ": "sz", "BJ": "bj"}
_PREFIX_EXCHANGE = {"sh": "SH", "sz": "SZ", "bj": "BJ"}


@dataclass(frozen=True)
class ParsedQuote:
    symbol: str  # canonical CODE.EXCHANGE
    code: str
    exchange: str
    name: str | None
    price: float
    change_pct: float
    volume: float
    timestamp: str
    source: str


def normalize_symbol(raw: str) -> tuple[str, str]:
    """Normalize `600000`, `600000.SH`, `sh600000` to `(code, EXCHANGE)`."""
    token = str(raw or "").strip().upper()
    if not token:
        raise ValueError("symbol 不能为空")
    if "." in token:
        code, _, exchange = token.partition(".")
        if len(code) == 6 and code.isdigit() and exchange in _EXCHANGE_PREFIX:
            return code, exchange
        raise ValueError(f"无效标的: {raw}")
    if len(token) == 8 and token[:2] in {"SH", "SZ", "BJ"} and token[2:].isdigit():
        return token[2:], token[:2]
    if len(token) == 6 and token.isdigit():
        if token[0] == "6":
            return token, "SH"
        if token[0] in {"0", "3"}:
            return token, "SZ"
        if token[0] in {"4", "8"}:
            return token, "BJ"
        return token, "SH"
    raise ValueError(f"无效标的: {raw}")


def canonical_symbol(raw: str) -> str:
    code, exchange = normalize_symbol(raw)
    return f"{code}.{exchange}"


def _source_symbol(code: str, exchange: str) -> str:
    return f"{_EXCHANGE_PREFIX.get(exchange, 'sh')}{code}"


def _finite(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _timestamp_from_compact(raw: str) -> str:
    text = raw.strip()
    if len(text) >= 14 and text[:14].isdigit():
        try:
            dt = datetime.strptime(text[:14], "%Y%m%d%H%M%S").replace(tzinfo=SHANGHAI_TZ)
            return dt.isoformat()
        except ValueError:
            return ""
    return ""


def parse_tencent_response(text: str) -> dict[str, ParsedQuote]:
    """Parse Tencent `v_sh600000=\"...\"` batch text into canonical-symbol quotes."""
    quotes: dict[str, ParsedQuote] = {}
    for match in _TENCENT_RE.finditer(text or ""):
        prefix, code, payload = match.groups()
        exchange = _PREFIX_EXCHANGE.get(prefix.lower())
        if exchange is None or not payload:
            continue
        fields = payload.split("~")
        if len(fields) < 6:
            continue
        price = _finite(fields[3] if len(fields) > 3 else None)
        if price is None or price <= 0:
            continue
        prev_close = _finite(fields[4] if len(fields) > 4 else None)
        change = _finite(fields[32] if len(fields) > 32 else None)
        if change is None and prev_close and prev_close > 0:
            change = (price - prev_close) / prev_close * 100
        volume = _finite(fields[36] if len(fields) > 36 else None)
        if volume is None:
            volume = _finite(fields[6] if len(fields) > 6 else None) or 0.0
        timestamp = _timestamp_from_compact(fields[30] if len(fields) > 30 else "")
        symbol = f"{code}.{exchange}"
        quotes[symbol] = ParsedQuote(
            symbol=symbol,
            code=code,
            exchange=exchange,
            name=fields[1].strip() or None,
            price=round(price, 4),
            change_pct=round(change or 0.0, 2),
            volume=round(max(0.0, volume), 2),
            timestamp=timestamp,
            source="tencent",
        )
    return quotes


def _timestamp_from_sina(date_text: str, time_text: str) -> str:
    try:
        dt = datetime.strptime(f"{date_text.strip()} {time_text.strip()}", "%Y-%m-%d %H:%M:%S")
        return dt.replace(tzinfo=SHANGHAI_TZ).isoformat()
    except ValueError:
        return ""


def parse_sina_response(text: str) -> dict[str, ParsedQuote]:
    """Parse Sina `var hq_str_sh600000=\"...\"` text (stock and index layouts)."""
    quotes: dict[str, ParsedQuote] = {}
    for match in _SINA_RE.finditer(text or ""):
        prefix, code, payload = match.groups()
        exchange = _PREFIX_EXCHANGE.get(prefix.lower())
        if exchange is None or not payload:
            continue
        fields = payload.split(",")
        if len(fields) < 4:
            continue
        name = fields[0].strip() or None
        reported: float | None = None
        if len(fields) >= 32 and "-" in fields[30]:
            price = _finite(fields[3])
            prev_close = _finite(fields[2])
            volume = _finite(fields[8]) or 0.0
            timestamp = _timestamp_from_sina(fields[30], fields[31] if len(fields) > 31 else "")
            stock_style = True
        else:
            price = _finite(fields[1])
            prev_close = None
            reported = _finite(fields[3] if len(fields) > 3 else None)
            volume = _finite(fields[4] if len(fields) > 4 else None) or 0.0
            timestamp = ""
            stock_style = False
        if price is None or price <= 0:
            continue
        if stock_style:
            change = (
                (price - prev_close) / prev_close * 100
                if prev_close is not None and prev_close > 0
                else 0.0
            )
        else:
            change = reported if reported is not None else 0.0
        symbol = f"{code}.{exchange}"
        quotes[symbol] = ParsedQuote(
            symbol=symbol,
            code=code,
            exchange=exchange,
            name=name,
            price=round(price, 4),
            change_pct=round(change, 2),
            volume=round(max(0.0, volume), 2),
            timestamp=timestamp,
            source="sina",
        )
    return quotes


def is_trading_session(now: datetime | None = None) -> bool:
    """A-share trading windows in Asia/Shanghai: 09:15-11:30, 13:00-15:05, Mon-Fri."""
    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=SHANGHAI_TZ)
    local = current.astimezone(SHANGHAI_TZ)
    if local.weekday() >= 5:
        return False
    clock = local.time()
    return any(start <= clock <= end for start, end in TRADING_WINDOWS)


HttpFetcher = Callable[[str, dict[str, str], float], str]


def _default_http_fetch(url: str, headers: dict[str, str], timeout: float) -> str:
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        return response.read().decode("gbk", errors="replace")


def fetch_source_quotes(
    symbols: Sequence[str],
    *,
    source: str,
    timeout: float = HTTP_TIMEOUT_SECONDS,
    http_fetch: HttpFetcher = _default_http_fetch,
) -> dict[str, ParsedQuote]:
    """Fetch batch quotes from Tencent or Sina using canonical symbols."""
    if not symbols:
        return {}
    keys: list[str] = []
    for raw in symbols:
        code, exchange = normalize_symbol(raw)
        token = _source_symbol(code, exchange)
        if token not in keys:
            keys.append(token)
    if source == "tencent":
        text = http_fetch(TENCENT_QUOTE_URL + ",".join(keys), dict(DEFAULT_HEADERS), timeout)
        return parse_tencent_response(text)
    if source == "sina":
        text = http_fetch(
            SINA_QUOTE_URL + ",".join(keys), dict(DEFAULT_HEADERS) | dict(SINA_HEADERS), timeout
        )
        return parse_sina_response(text)
    raise ValueError(f"不支持的报价源: {source}")


class QuoteSourceManager:
    """Tencent primary / Sina fallback with consecutive-failure degradation."""

    def __init__(
        self,
        *,
        failure_threshold: int = SOURCE_FAILURE_THRESHOLD,
        http_fetch: HttpFetcher = _default_http_fetch,
    ) -> None:
        self.failure_threshold = max(1, int(failure_threshold))
        self._http_fetch = http_fetch
        self.active_source = "tencent"
        self.primary_failures = 0
        self.fallback_failures = 0

    def fetch(
        self, symbols: Sequence[str], *, timeout: float = HTTP_TIMEOUT_SECONDS
    ) -> tuple[dict[str, ParsedQuote], str]:
        if not symbols:
            return {}, self.active_source
        if self.active_source == "tencent":
            quotes = self._try("tencent", symbols, timeout)
            if quotes:
                self.primary_failures = 0
                return quotes, "tencent"
            self.primary_failures += 1
            if self.primary_failures < self.failure_threshold:
                return {}, "tencent"
            self.active_source = "sina"
        fallback = self._try("sina", symbols, timeout)
        if fallback:
            self.fallback_failures = 0
            return fallback, "sina"
        self.fallback_failures += 1
        # 备源异常时尝试回切主源，避免长期不可用。
        recovered = self._try("tencent", symbols, timeout)
        if recovered:
            self.active_source = "tencent"
            self.primary_failures = 0
            return recovered, "tencent"
        return {}, "sina"

    def _try(self, source: str, symbols: Sequence[str], timeout: float) -> dict[str, ParsedQuote]:
        try:
            return fetch_source_quotes(
                symbols, source=source, timeout=timeout, http_fetch=self._http_fetch
            )
        except Exception:  # noqa: BLE001 - source failure must degrade, never crash caller
            return {}
