"""Optional BaoStock fallback adapter (Phase N; personal research / non-commercial only).

Compliance boundary: see `docs/data-sources.md` §8. `baostock` is NOT a core dependency;
import is lazy/optional and `health_check` never performs network calls. All calls go
through `ProviderInvoker` (timeout / retry / rate-limit); failures return structured
ProviderError. Used only as an explicit opt-in fallback when
`MARKET_DATA_FALLBACK_PROVIDER=baostock` and the primary source fails for a target.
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
    import baostock as _baostock_lib
except ImportError:  # optional dependency not installed
    _baostock_lib = None

logger = get_logger(__name__)
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
BAOSTOCK_USAGE_BOUNDARY = (
    "BaoStock (Personal Research / Non-Commercial only; "
    "fallback source only, no public service, no redistribution, no automated scraping)"
)
BAOSTOCK_CAPABILITIES = ProviderCapabilities(
    name="baostock",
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

# BaoStock adjustflag: 1=后复权(hfq), 2=前复权(qfq), 3=不复权(none).
_BAOSTOCK_ADJUST_MAP: dict[str, str] = {"none": "3", "qfq": "2", "hfq": "1"}
_BAR_FIELDS = "date,code,open,high,low,close,volume,amount,adjustflag,tradestatus,pctChg,isST"
_INDEX_FIELDS = "date,code,open,high,low,close,volume,amount,pctChg"
_SUSPENDED_FLAG = "0"


def _bs_code(code: str, exchange: str) -> str:
    """BaoStock symbol format: `sh.600000` / `sz.000001` / `bj.430047`."""
    return f"{exchange.lower()}.{code}"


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


def _classify_error(exc: Exception) -> ProviderError:
    if isinstance(exc, ProviderError):
        return exc
    text = str(exc).lower()
    if "timeout" in text or "timed out" in text:
        return ProviderTimeoutError(f"BaoStock request timed out: {exc}")
    if "rate" in text or "429" in text or "too many requests" in text:
        return ProviderRateLimitedError(f"BaoStock rate limited: {exc}")
    if "403" in text or "access denied" in text or "forbidden" in text:
        return ProviderAccessDeniedError(f"BaoStock access denied: {exc}")
    return ProviderError(f"BaoStock call failed: {exc}")


def _result_rows(result: Any) -> list[dict[str, str]]:
    """Normalize a BaoStock result set (or an offline fixture) into list-of-dicts."""
    if result is None:
        return []
    error_code = getattr(result, "error_code", "0")
    if str(error_code) not in {"0", ""}:
        raise ProviderError(f"BaoStock 查询失败: {getattr(result, 'error_msg', error_code)}")
    fields = list(getattr(result, "fields", None) or [])
    rows: list[dict[str, str]] = []
    next_fn = getattr(result, "next", None)
    get_row = getattr(result, "get_row_data", None)
    if callable(next_fn) and callable(get_row):
        while next_fn():
            row = list(get_row() or [])
            if fields:
                rows.append({k: str(row[i]) if i < len(row) else "" for i, k in enumerate(fields)})
            else:
                rows.append({str(i): str(v) for i, v in enumerate(row)})
        return rows
    if isinstance(result, list):
        for item in result:
            if isinstance(item, dict):
                rows.append({str(k): str(v) for k, v in item.items()})
            elif fields:
                rows.append(
                    {k: str(item[i]) if i < len(item) else "" for i, k in enumerate(fields)}
                )
        return rows
    return rows


class BaoStockProvider:
    """Adaptive MarketDataProvider backed by optional `baostock` package (opt-in only)."""

    name = "baostock"
    capabilities = BAOSTOCK_CAPABILITIES
    usage_boundary = BAOSTOCK_USAGE_BOUNDARY

    def __init__(
        self,
        *,
        baostock_module: Any = None,
        invoker: ProviderInvoker | None = None,
        min_interval_seconds: float | None = None,
        sleep_func: Callable[[float], None] = time.sleep,
        monotonic_func: Callable[[], float] = time.monotonic,
    ) -> None:
        settings = get_settings()
        self._bs = baostock_module if baostock_module is not None else _baostock_lib
        self._min_interval = (
            float(min_interval_seconds)
            if min_interval_seconds is not None
            else float(settings.baostock_request_interval_sec)
        )
        self._sleep = sleep_func
        self._monotonic = monotonic_func
        self._last_call_at: float | None = None
        self._logged_in = False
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
        """Serialize requests with a configurable minimum interval (anti-crawl)."""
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
        if self._bs is None:
            self._diagnostics["failures"] += 1
            self._diagnostics["last_error"] = "baostock optional dependency not installed"
            raise ProviderError("BaoStock 可选依赖未安装；请执行 pip install -e '.[baostock]'")
        return self._bs

    def _invoke(self, operation: Callable[[], Any]) -> Any:
        try:
            return self._invoker.invoke(operation)
        except ProviderError as exc:
            self._diagnostics["failures"] += 1
            self._diagnostics["last_error"] = str(exc)
            logger.warning("baostock call failed error=%s", exc)
            raise

    def _ensure_login(self) -> None:
        if self._logged_in:
            return
        module = self._require_module()
        login = getattr(module, "login", None)
        if callable(login):
            self._diagnostics["calls"] += 1
            self._throttle()
            res = self._invoke(lambda: login())
            if str(getattr(res, "error_code", "0")) not in {"0", ""}:
                raise ProviderError(f"BaoStock 登录失败: {getattr(res, 'error_msg', '')}")
        self._logged_in = True

    def _query_k_data(
        self,
        code: str,
        fields: str,
        start: date | None,
        end: date | None,
        adjust_flag: str,
    ) -> list[dict[str, str]]:
        module = self._require_module()
        fn = getattr(module, "query_history_k_data_plus", None)
        if fn is None or not callable(fn):
            raise ProviderError("BaoStock 缺少接口 query_history_k_data_plus")
        self._diagnostics["calls"] += 1
        self._throttle()
        start_text = start.isoformat() if start else "1990-01-01"
        end_text = end.isoformat() if end else datetime.now(SHANGHAI_TZ).date().isoformat()

        def _operation() -> Any:
            try:
                return fn(
                    code,
                    fields,
                    start_date=start_text,
                    end_date=end_text,
                    frequency="d",
                    adjustflag=adjust_flag,
                )
            except Exception as exc:  # noqa: BLE001
                raise _classify_error(exc) from exc

        return _result_rows(self._invoke(_operation))

    def health_check(self) -> HealthStatus:
        """Local capability check only — never performs network calls."""
        if self._bs is None:
            return HealthStatus(
                healthy=False,
                message="baostock optional dependency not installed (pip install -e '.[baostock]'); fallback source only",
                checked_at=datetime.now(UTC),
            )
        return HealthStatus(
            healthy=True,
            message=BAOSTOCK_USAGE_BOUNDARY,
            checked_at=datetime.now(UTC),
        )

    def list_instruments(self) -> list[InstrumentDTO]:
        module = self._require_module()
        fn = getattr(module, "query_stock_basic", None)
        if fn is None or not callable(fn):
            raise ProviderError("BaoStock 缺少接口 query_stock_basic")
        self._ensure_login()
        self._diagnostics["calls"] += 1
        self._throttle()

        def _operation() -> Any:
            try:
                return fn()
            except Exception as exc:  # noqa: BLE001
                raise _classify_error(exc) from exc

        rows = _result_rows(self._invoke(_operation))
        out: list[InstrumentDTO] = []
        for row in rows:
            bs_code = str(row.get("code") or "").strip()
            name = str(row.get("code_name") or row.get("name") or "").strip()
            if "." not in bs_code or not name:
                continue
            prefix, _, digits = bs_code.partition(".")
            exchange = prefix.upper()
            if exchange not in {"SH", "SZ", "BJ"} or not digits.isdigit():
                continue
            status = "listed" if str(row.get("status", "1")).strip() != "0" else "delisted"
            out.append(
                InstrumentDTO(
                    code=digits.zfill(6),
                    exchange=exchange,
                    name=name,
                    security_type="stock",
                    listing_status=status,
                    source="baostock",
                )
            )
        if not out:
            raise ProviderError("BaoStock 证券列表缺少标准字段（code/code_name）")
        return out

    def trading_days(self, start: date, end: date) -> set[date]:
        module = self._require_module()
        fn = getattr(module, "query_trade_dates", None)
        if fn is None or not callable(fn):
            raise ProviderError("BaoStock 缺少接口 query_trade_dates")
        self._ensure_login()
        self._diagnostics["calls"] += 1
        self._throttle()

        def _operation() -> Any:
            try:
                return fn(start_date=start.isoformat(), end_date=end.isoformat())
            except Exception as exc:  # noqa: BLE001
                raise _classify_error(exc) from exc

        rows = _result_rows(self._invoke(_operation))
        days: set[date] = set()
        for row in rows:
            if str(row.get("is_trading_day", "1")).strip() != "1":
                continue
            raw = row.get("calendar_date") or row.get("date")
            if not raw:
                continue
            try:
                d = _parse_date(raw)
            except (ValueError, TypeError):
                continue
            if start <= d <= end:
                days.add(d)
        return days

    def _bars_from_rows(
        self,
        rows: list[dict[str, str]],
        *,
        code: str,
        exchange: str,
        adjust: str,
        start: date | None,
        end: date | None,
        version: str,
    ) -> list[BarDTO]:
        bars: list[BarDTO] = []
        for row in rows:
            date_raw = row.get("date")
            if not date_raw:
                continue
            try:
                trade_date = _parse_date(date_raw)
            except (ValueError, TypeError):
                continue
            if start is not None and trade_date < start:
                continue
            if end is not None and trade_date > end:
                continue
            try:
                o = _parse_float(row.get("open"))
                c = _parse_float(row.get("close"))
                h = _parse_float(row.get("high", max(o, c)))
                lo = _parse_float(row.get("low", min(o, c)))
            except (ValueError, TypeError):
                continue
            # Conservative disclosure proxy: A-share daily close published by 17:00 Asia/Shanghai.
            disclosed_at = datetime.combine(trade_date, dt_time(17, 0), tzinfo=SHANGHAI_TZ)
            flags: tuple[str, ...] = ()
            if row.get("tradestatus") == _SUSPENDED_FLAG:
                flags = ("suspended",)
            bars.append(
                BarDTO(
                    code=code,
                    exchange=exchange,
                    trade_date=trade_date,
                    open=o,
                    high=h,
                    low=lo,
                    close=c,
                    volume=_parse_float(row.get("volume")),
                    amount=_parse_float(row.get("amount")),
                    adjust_type=adjust,
                    business_time=trade_date,
                    disclosed_at=disclosed_at,
                    source="baostock",
                    source_version=version,
                    revision=0,
                    is_delayed=True,
                    quality_flags=flags,
                )
            )
        return bars

    def _version(self) -> str:
        module = self._bs
        return str(getattr(module, "version", getattr(module, "__version__", "baostock")))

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
        self._ensure_login()
        rows = self._query_k_data(
            _bs_code(code, exchange),
            _BAR_FIELDS,
            start,
            end,
            _BAOSTOCK_ADJUST_MAP[adjust],
        )
        return self._bars_from_rows(
            rows,
            code=code,
            exchange=exchange,
            adjust=adjust,
            start=start,
            end=end,
            version=self._version(),
        )

    def get_index_daily_bars(
        self,
        code: str,
        exchange: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[BarDTO]:
        """Fetch a core index daily series (BaoStock `query_history_k_data_plus`)."""
        self._ensure_login()
        rows = self._query_k_data(
            _bs_code(code, exchange),
            _INDEX_FIELDS,
            start,
            end,
            _BAOSTOCK_ADJUST_MAP["none"],
        )
        return self._bars_from_rows(
            rows,
            code=code,
            exchange=exchange,
            adjust="none",
            start=start,
            end=end,
            version=self._version(),
        )
