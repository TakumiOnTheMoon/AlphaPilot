"""Optional AKShare adapter (Phase F; personal research / non-commercial only).

Compliance boundary: see `docs/data-sources.md` §5. `akshare` is NOT a core dependency;
import is lazy/optional and health_check never performs network calls. All calls go through
`ProviderInvoker` (timeout / retry / rate-limit); failures return structured ProviderError.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from datetime import time as dt_time
from typing import Any
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.core.errors import (
    ProviderAccessDeniedError,
    ProviderError,
    ProviderRateLimitedError,
    ProviderTimeoutError,
)
from app.core.logging import get_logger
from app.providers.contracts import (
    BarDTO,
    HealthStatus,
    InstrumentDTO,
    ProviderCapabilities,
)
from app.providers.governance import ProviderInvoker, RateLimiter, RetryPolicy

try:
    import akshare as _akshare_lib
except ImportError:  # optional dependency not installed
    _akshare_lib = None

logger = get_logger(__name__)
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
AKSHARE_USAGE_BOUNDARY = (
    "AKShare (Personal Research / Non-Commercial only; "
    "no public service, no redistribution, no automated high-frequency scraping)"
)
AKSHARE_CAPABILITIES = ProviderCapabilities(
    name="akshare",
    markets=("CN",),
    instruments=True,
    quotes=False,
    daily_bars=True,
    intraday_bars=False,
    financials=False,
    announcements=False,
    trading_calendar=True,
    adjust_modes=("none", "qfq", "hfq"),
    realtime=False,
)


def _infer_exchange(code: str) -> str:
    if code.startswith("6"):
        return "SH"
    if code.startswith(("0", "3")):
        return "SZ"
    if code.startswith(("4", "8")):
        return "BJ"
    return "SH"


def _records(frame: Any) -> list[dict[str, Any]]:
    """Accept pandas DataFrame or plain list-of-dicts (for offline fixture tests)."""
    if frame is None:
        return []
    if isinstance(frame, list):
        return [dict(row) for row in frame]
    if getattr(frame, "empty", False):
        return []
    if hasattr(frame, "to_dict"):
        return list(frame.to_dict("records"))
    raise ProviderError("AKShare returned an unsupported data frame type")


def _parse_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip()[:10])


def _parse_float(value: Any) -> float:
    if value is None or str(value).strip() in {"", "-", "nan", "None"}:
        return 0.0
    return float(value)


_AKSHARE_ADJUST_MAP: dict[str, str] = {"none": "", "qfq": "qfq", "hfq": "hfq"}


def _classify_error(exc: Exception) -> ProviderError:
    if isinstance(exc, ProviderError):
        return exc
    text = str(exc).lower()
    if "timeout" in text or "timed out" in text:
        return ProviderTimeoutError(f"AKShare request timed out: {exc}")
    if "rate" in text or "429" in text or "too many requests" in text:
        return ProviderRateLimitedError(f"AKShare rate limited: {exc}")
    if "403" in text or "access denied" in text or "forbidden" in text:
        return ProviderAccessDeniedError(f"AKShare access denied: {exc}")
    return ProviderError(f"AKShare call failed: {exc}")


class AKShareProvider:
    """Adaptive MarketDataProvider backed by optional `akshare` package (opt-in only)."""

    name = "akshare"
    capabilities = AKSHARE_CAPABILITIES
    usage_boundary = AKSHARE_USAGE_BOUNDARY

    def __init__(
        self,
        *,
        akshare_module: Any = None,
        invoker: ProviderInvoker | None = None,
        min_interval_seconds: float | None = None,
        sleep_func: Callable[[float], None] = time.sleep,
        monotonic_func: Callable[[], float] = time.monotonic,
    ) -> None:
        settings = get_settings()
        self._ak = akshare_module if akshare_module is not None else _akshare_lib
        self._min_interval = (
            float(min_interval_seconds)
            if min_interval_seconds is not None
            else float(settings.akshare_request_interval_sec)
        )
        self._sleep = sleep_func
        self._monotonic = monotonic_func
        self._last_call_at: float | None = None
        self._invoker = invoker or ProviderInvoker(
            timeout_seconds=settings.provider_timeout_seconds,
            retry=RetryPolicy(
                max_retries=settings.provider_max_retries,
                backoff_base=settings.akshare_retry_backoff_sec,
            ),
            rate_limiter=RateLimiter(permits_per_second=settings.provider_rate_limit_per_second),
        )
        self._diagnostics: dict[str, Any] = {
            "last_error": None,
            "calls": 0,
            "failures": 0,
            "last_wait_sec": 0.0,
        }

    def _throttle(self) -> None:
        """Serialize requests with a configurable minimum interval (anti-crawl, default 2s)."""
        if self._min_interval <= 0:
            return
        now = self._monotonic()
        wait = 0.0
        if self._last_call_at is not None:
            wait = self._min_interval - (now - self._last_call_at)
        if wait > 0:
            self._sleep(wait)
            self._diagnostics["last_wait_sec"] = round(wait, 3)
        self._last_call_at = self._monotonic()

    @property
    def diagnostics(self) -> dict[str, Any]:
        return self._diagnostics

    def _require_module(self) -> Any:
        if self._ak is None:
            self._diagnostics["failures"] += 1
            self._diagnostics["last_error"] = "akshare optional dependency not installed"
            raise ProviderError("AKShare 可选依赖未安装；请执行 pip install -e '.[akshare]'")
        return self._ak

    def _call(self, method_name: str, *args, **kwargs) -> Any:
        module = self._require_module()
        fn = getattr(module, method_name, None)
        if fn is None or not callable(fn):
            raise ProviderError(f"AKShare 缺少接口 {method_name}")
        self._diagnostics["calls"] += 1
        self._throttle()

        def _operation() -> Any:
            try:
                return fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                raise _classify_error(exc) from exc

        try:
            return self._invoker.invoke(_operation)
        except ProviderError as exc:
            self._diagnostics["failures"] += 1
            self._diagnostics["last_error"] = str(exc)
            logger.warning("akshare call failed method=%s error=%s", method_name, exc)
            raise

    def health_check(self) -> HealthStatus:
        """Local capability check only — never performs network calls."""
        if self._ak is None:
            return HealthStatus(
                healthy=False,
                message="akshare optional dependency not installed (pip install -e '.[akshare]'); personal research / non-commercial only",
                checked_at=datetime.now(UTC),
            )
        return HealthStatus(
            healthy=True,
            message=AKSHARE_USAGE_BOUNDARY,
            checked_at=datetime.now(UTC),
        )

    def list_instruments(self) -> list[InstrumentDTO]:
        rows = _records(self._call("stock_info_a_code_name"))
        if not rows:
            raise ProviderError("AKShare 返回空的证券列表")
        out: list[InstrumentDTO] = []
        for row in rows:
            code = str(row.get("code") or row.get("代码") or "").strip()
            name = str(row.get("name") or row.get("名称") or "").strip()
            if not code or not name:
                continue
            out.append(
                InstrumentDTO(
                    code=code.zfill(6),
                    exchange=_infer_exchange(code),
                    name=name,
                    source="akshare",
                )
            )
        if not out:
            raise ProviderError("AKShare 证券列表缺少 code/name 字段")
        return out

    def trading_days(self, start: date, end: date) -> set[date]:
        rows = _records(self._call("tool_trade_date_hist_sina"))
        days: set[date] = set()
        for row in rows:
            try:
                d = _parse_date(row.get("trade_date") or row.get("日期"))
            except (ValueError, TypeError):
                continue
            if start <= d <= end:
                days.add(d)
        return days

    def get_daily_bars(
        self,
        code: str,
        exchange: str,
        start: date | None = None,
        end: date | None = None,
        adjust: str = "none",
    ) -> list[BarDTO]:
        if adjust not in self.capabilities.adjust_modes:
            raise ProviderError(f"不支持的复权口径: {adjust}")
        # AKShare expects "" for unadjusted (our internal "none").
        ak_adjust = _AKSHARE_ADJUST_MAP[adjust]
        kwargs: dict[str, Any] = {
            "symbol": code,
            "period": "daily",
            "start_date": start.strftime("%Y%m%d") if start else "19700101",
            "end_date": (
                end.strftime("%Y%m%d") if end else datetime.now(SHANGHAI_TZ).strftime("%Y%m%d")
            ),
            "adjust": ak_adjust,
        }
        rows = _records(self._call("stock_zh_a_hist", **kwargs))
        if not rows:
            return []
        version = str(getattr(self._ak, "__version__", "akshare"))
        bars: list[BarDTO] = []
        for row in rows:
            if "日期" not in row or "收盘" not in row or "开盘" not in row:
                raise ProviderError("AKShare 日线返回缺少标准字段（日期/开盘/收盘）")
            trade_date = _parse_date(row["日期"])
            o = _parse_float(row["开盘"])
            c = _parse_float(row["收盘"])
            h = _parse_float(row.get("最高", max(o, c)))
            lo = _parse_float(row.get("最低", min(o, c)))
            # Conservative disclosure proxy: A-share daily close published by 17:00 Asia/Shanghai.
            disclosed_at = datetime.combine(trade_date, dt_time(17, 0), tzinfo=SHANGHAI_TZ)
            bars.append(
                BarDTO(
                    code=code,
                    exchange=exchange,
                    trade_date=trade_date,
                    open=o,
                    high=h,
                    low=lo,
                    close=c,
                    volume=_parse_float(row.get("成交量")),
                    amount=_parse_float(row.get("成交额")),
                    adjust_type=adjust,
                    business_time=trade_date,
                    disclosed_at=disclosed_at,
                    source="akshare",
                    source_version=version,
                    revision=0,
                    is_delayed=True,
                )
            )
        return bars

    def get_index_daily_bars(
        self,
        code: str,
        exchange: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[BarDTO]:
        """Fetch a core index daily series (`index_zh_daily_sina`, legacy alias fallback)."""
        symbol = f"{exchange.lower()}{code}"
        module = self._require_module()
        method = next(
            (
                name
                for name in ("index_zh_daily_sina", "stock_zh_index_daily")
                if callable(getattr(module, name, None))
            ),
            None,
        )
        if method is None:
            raise ProviderError(
                "AKShare 缺少指数日线接口（index_zh_daily_sina / stock_zh_index_daily）"
            )
        rows = _records(self._call(method, symbol=symbol))
        if not rows:
            return []
        version = str(getattr(self._ak, "__version__", "akshare"))
        bars: list[BarDTO] = []
        for row in rows:
            date_raw = row.get("date", row.get("日期"))
            close_raw = row.get("close", row.get("收盘"))
            open_raw = row.get("open", row.get("开盘"))
            if date_raw is None or close_raw is None or open_raw is None:
                raise ProviderError("AKShare 指数日线返回缺少标准字段（date/open/close）")
            trade_date = _parse_date(date_raw)
            if start is not None and trade_date < start:
                continue
            if end is not None and trade_date > end:
                continue
            o = _parse_float(open_raw)
            c = _parse_float(close_raw)
            h = _parse_float(row.get("high", row.get("最高", max(o, c))))
            lo = _parse_float(row.get("low", row.get("最低", min(o, c))))
            disclosed_at = datetime.combine(trade_date, dt_time(17, 0), tzinfo=SHANGHAI_TZ)
            bars.append(
                BarDTO(
                    code=code,
                    exchange=exchange,
                    trade_date=trade_date,
                    open=o,
                    high=h,
                    low=lo,
                    close=c,
                    volume=_parse_float(row.get("volume", row.get("成交量"))),
                    amount=_parse_float(row.get("amount", row.get("成交额"))),
                    adjust_type="none",
                    business_time=trade_date,
                    disclosed_at=disclosed_at,
                    source="akshare",
                    source_version=version,
                    revision=0,
                    is_delayed=True,
                )
            )
        return bars
