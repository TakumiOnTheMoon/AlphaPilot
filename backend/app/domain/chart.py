"""Phase Q Stage 2: pure-function chart series helpers (MA + range + B/S markers).

No I/O, no DB, no chart library. The API assembles normalized bars/trades and calls these
deterministic helpers so the same arithmetic is easy to unit test and reuse.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

MA_WINDOWS: tuple[int, ...] = (5, 10, 20, 60)
CHART_RANGES: dict[str, int] = {
    "1m": 30,
    "3m": 90,
    "6m": 180,
    "1y": 365,
}
CHART_NOTICE = (
    "K 线图基于系统已入库的标准化日线（未复权）与本地手工账本标记，仅用于研究辅助；"
    "不含实时行情或交易指令，不构成投资建议，不接入券商交易。"
)


def normalize_range_key(value: str | None) -> str:
    """Validate the 1M/3M/6M/1Y range selector (case-insensitive, default 6m)."""
    key = (value or "6m").strip().lower()
    if key not in CHART_RANGES:
        allowed = ", ".join(CHART_RANGES)
        raise ValueError(f"不支持的图表周期: {value}（仅允许 {allowed}）")
    return key


@dataclass(frozen=True)
class ChartBarInput:
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    amount: float = 0.0
    source: str = "mock"
    quality_status: str = "ok"


@dataclass(frozen=True)
class ChartBarPoint:
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: float
    source: str
    quality_status: str
    moving_averages: dict[int, float | None]


@dataclass(frozen=True)
class ChartTradeInput:
    tx_id: int
    trade_date: date
    side: str  # "B" = BUY, "S" = SELL
    price: float
    quantity: float
    account_id: int | None = None
    note: str | None = None


@dataclass(frozen=True)
class ChartMarker:
    trade_date: date
    side: str
    price: float
    quantity: float
    tx_id: int
    account_id: int | None = None
    note: str | None = None


@dataclass(frozen=True)
class ChartSeries:
    range_key: str
    start_date: date | None
    end_date: date | None
    bars: list[ChartBarPoint]
    ma_windows: tuple[int, ...] = MA_WINDOWS


def compute_moving_averages(
    closes: Sequence[float], windows: Sequence[int] = MA_WINDOWS
) -> dict[int, list[float | None]]:
    """Simple moving averages for each window (None until enough closes exist)."""
    out: dict[int, list[float | None]] = {}
    values = [float(c) for c in closes]
    for window in windows:
        if window <= 0:
            raise ValueError("均线窗口必须大于 0")
        series: list[float | None] = []
        running = 0.0
        for idx, close in enumerate(values):
            running += close
            if idx >= window:
                running -= values[idx - window]
            if idx + 1 >= window:
                series.append(round(running / window, 4))
            else:
                series.append(None)
        out[int(window)] = series
    return out


def build_chart_series(
    bars: Sequence[ChartBarInput],
    *,
    range_key: str = "6m",
    ma_windows: Sequence[int] = MA_WINDOWS,
) -> ChartSeries:
    """Compute MAs over full history, then slice the latest N calendar days for display.

    Anchoring on the latest available trade date keeps charts deterministic for both
    Mock data (fixed end date) and real synced data.
    """
    key = normalize_range_key(range_key)
    ordered = sorted(bars, key=lambda b: b.trade_date)
    windows = tuple(int(w) for w in ma_windows)
    if not ordered:
        return ChartSeries(
            range_key=key, start_date=None, end_date=None, bars=[], ma_windows=windows
        )
    latest = ordered[-1].trade_date
    cutoff = latest - timedelta(days=CHART_RANGES[key])
    averages = compute_moving_averages([b.close for b in ordered], windows)
    points: list[ChartBarPoint] = []
    for idx, bar in enumerate(ordered):
        if bar.trade_date < cutoff:
            continue
        points.append(
            ChartBarPoint(
                trade_date=bar.trade_date,
                open=bar.open,
                high=bar.high,
                low=bar.low,
                close=bar.close,
                volume=bar.volume,
                amount=bar.amount,
                source=bar.source,
                quality_status=bar.quality_status,
                moving_averages={w: averages[w][idx] for w in windows},
            )
        )
    return ChartSeries(
        range_key=key,
        start_date=points[0].trade_date if points else None,
        end_date=points[-1].trade_date if points else None,
        bars=points,
        ma_windows=windows,
    )


def align_trade_markers(
    trades: Sequence[ChartTradeInput], bars: Sequence[ChartBarPoint]
) -> list[ChartMarker]:
    """Map personal BUY/SELL trades onto displayed bars (next trading day when needed)."""
    if not bars:
        return []
    displayed = sorted(bars, key=lambda b: b.trade_date)
    start, end = displayed[0].trade_date, displayed[-1].trade_date
    markers: list[ChartMarker] = []
    for tx in sorted(trades, key=lambda t: (t.trade_date, t.tx_id)):
        side = tx.side.strip().upper()
        if side not in {"B", "S"}:
            continue
        if tx.trade_date < start or tx.trade_date > end:
            continue
        aligned = next((b for b in displayed if b.trade_date >= tx.trade_date), displayed[-1])
        price = float(tx.price)
        if price <= 0:
            price = float(aligned.close)
        markers.append(
            ChartMarker(
                trade_date=aligned.trade_date,
                side=side,
                price=round(price, 4),
                quantity=round(float(tx.quantity or 0.0), 4),
                tx_id=tx.tx_id,
                account_id=tx.account_id,
                note=tx.note,
            )
        )
    return markers
