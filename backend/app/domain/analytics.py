"""Phase W: pure-function per-symbol analytics snapshot (DB-free, deterministic).

Computes a compact, reproducible analytics summary from a single security's trusted daily
bars (ascending by trade date):

- ``annualized_volatility_pct`` — annualized stdev of daily simple returns (252 days).
- ``beta`` — optional sensitivity vs. a benchmark series aligned by common length.
- ``sharpe_ratio`` — annualized Sharpe (risk-free rate configurable).
- ``max_drawdown_pct`` — peak-to-trough drawdown of the close series.
- ``ma_alignment`` — short/mid/long moving-average alignment state (bullish/bearish/mixed).
- ``rsi_14`` — Wilder RSI(14) on closes.
- ``bollinger_position`` — where the last close sits in the 20-day ±2σ band (0~1, clamped).
- ``trend_score`` — bounded -100~100 heuristic trend score (moving averages + momentum).

All outputs are research aids only; missing/short data yields ``None`` fields, never raises.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

TRADING_DAYS_PER_YEAR = 252
DEFAULT_RISK_FREE_RATE = 0.02

ANALYTICS_NOTE = (
    "个股分析快照仅基于已入库可信日线做确定性统计（波动率/Beta/夏普/回撤/均线排列/RSI/布林位置/趋势评分），"
    "用于研究辅助；不构成投资建议或收益保证，不写账本、不触发交易。"
)


@dataclass(frozen=True)
class AnalyticsBar:
    """Minimal bar shape needed for analytics (trade_date + close + optional volume)."""

    trade_date: str
    close: float
    volume: float = 0.0


@dataclass
class SymbolAnalytics:
    """Analytics summary for one symbol at a point in time."""

    symbol: str
    as_of_date: str | None = None
    bar_count: int = 0
    last_close: float | None = None
    annualized_volatility_pct: float | None = None
    beta: float | None = None
    sharpe_ratio: float | None = None
    max_drawdown_pct: float | None = None
    ma_alignment: str | None = None
    ma5: float | None = None
    ma10: float | None = None
    ma20: float | None = None
    ma60: float | None = None
    rsi_14: float | None = None
    bollinger_position: float | None = None
    trend_score: float | None = None
    # Phase X: benchmark-derived metrics (date-aligned; None when unavailable).
    benchmark_symbol: str | None = None
    alpha_annualized: float | None = None
    correlation_to_benchmark: float | None = None
    benchmark_window_days: int | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
    notice: str = ANALYTICS_NOTE

    def to_metrics_json(self) -> dict[str, Any]:
        """Flatten into the JSON payload stored in ``symbol_analytics_snapshots.metrics_json``."""
        return {
            "symbol": self.symbol,
            "as_of_date": self.as_of_date,
            "bar_count": self.bar_count,
            "last_close": self.last_close,
            "annualized_volatility_pct": self.annualized_volatility_pct,
            "beta": self.beta,
            "sharpe_ratio": self.sharpe_ratio,
            "max_drawdown_pct": self.max_drawdown_pct,
            "ma_alignment": self.ma_alignment,
            "ma5": self.ma5,
            "ma10": self.ma10,
            "ma20": self.ma20,
            "ma60": self.ma60,
            "rsi_14": self.rsi_14,
            "bollinger_position": self.bollinger_position,
            "trend_score": self.trend_score,
            "benchmark_symbol": self.benchmark_symbol,
            "alpha_annualized": self.alpha_annualized,
            "correlation_to_benchmark": self.correlation_to_benchmark,
            "benchmark_window_days": self.benchmark_window_days,
        }


def _daily_returns(closes: Sequence[float]) -> list[float]:
    out: list[float] = []
    for prev, cur in zip(closes, closes[1:], strict=False):
        if prev > 0:
            out.append((cur - prev) / prev)
    return out


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _stdev(values: Sequence[float]) -> float:
    return statistics.stdev(values) if len(values) >= 2 else 0.0


def compute_volatility_pct(closes: Sequence[float]) -> float | None:
    returns = _daily_returns(closes)
    if len(returns) < 2:
        return None
    return round(_stdev(returns) * math.sqrt(TRADING_DAYS_PER_YEAR) * 100, 2)


def compute_sharpe(
    closes: Sequence[float], *, risk_free_rate: float = DEFAULT_RISK_FREE_RATE
) -> float | None:
    returns = _daily_returns(closes)
    if len(returns) < 2:
        return None
    sd = _stdev(returns)
    if sd <= 0:
        return None
    daily_rf = risk_free_rate / TRADING_DAYS_PER_YEAR
    excess = _mean([r - daily_rf for r in returns])
    return round((excess / sd) * math.sqrt(TRADING_DAYS_PER_YEAR), 2)


def compute_max_drawdown_pct(closes: Sequence[float]) -> float | None:
    if not closes:
        return None
    peak = 0.0
    max_dd = 0.0
    for c in closes:
        peak = max(peak, c)
        if peak > 0:
            max_dd = max(max_dd, (peak - c) / peak * 100.0)
    return round(max_dd, 2)


def compute_beta(
    closes: Sequence[float],
    bench_closes: Sequence[float] | None,
) -> float | None:
    """Beta of the symbol vs. benchmark using aligned daily returns (common length)."""
    if not bench_closes:
        return None
    n = min(len(closes), len(bench_closes))
    if n < 3:
        return None
    sym_ret = _daily_returns(list(closes[-n:]))
    bench_ret = _daily_returns(list(bench_closes[-n:]))
    m = min(len(sym_ret), len(bench_ret))
    if m < 2:
        return None
    sym_ret = sym_ret[-m:]
    bench_ret = bench_ret[-m:]
    b_mean = _mean(bench_ret)
    var = sum((b - b_mean) ** 2 for b in bench_ret) / m
    if var <= 0:
        return None
    s_mean = _mean(sym_ret)
    cov = sum((s - s_mean) * (b - b_mean) for s, b in zip(sym_ret, bench_ret, strict=True)) / m
    return round(cov / var, 3)


def _sma(closes: Sequence[float], window: int) -> float | None:
    if window < 1 or len(closes) < window:
        return None
    return round(sum(closes[-window:]) / window, 4)


DEFAULT_MIN_BENCHMARK_OVERLAP = 20


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Pearson correlation coefficient; None on zero variance or insufficient sample."""
    n = min(len(xs), len(ys))
    if n < 2:
        return None
    xs = xs[-n:]
    ys = ys[-n:]
    mx = _mean(xs)
    my = _mean(ys)
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    if vx <= 0 or vy <= 0:
        return None
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    return round(cov / math.sqrt(vx * vy), 4)


def compute_correlation(
    closes: Sequence[float],
    bench_closes: Sequence[float] | None,
) -> float | None:
    """Pearson correlation of daily returns vs. benchmark (aligned by common length)."""
    if not bench_closes:
        return None
    n = min(len(closes), len(bench_closes))
    if n < 3:
        return None
    sym_ret = _daily_returns(list(closes[-n:]))
    bench_ret = _daily_returns(list(bench_closes[-n:]))
    return _pearson(sym_ret, bench_ret)


@dataclass
class BenchmarkMetrics:
    """Date-aligned benchmark-relative analytics (all None when unavailable)."""

    beta: float | None = None
    correlation: float | None = None
    alpha_annualized: float | None = None
    window_days: int | None = None


def compute_benchmark_metrics(
    symbol_bars: Sequence[AnalyticsBar],
    benchmark_bars: Sequence[AnalyticsBar] | None,
    *,
    min_overlap: int = DEFAULT_MIN_BENCHMARK_OVERLAP,
) -> BenchmarkMetrics:
    """Date-aligned benchmark metrics (beta / correlation / annualized alpha).

    Aligns by strict trade-date inner join; requires at least ``min_overlap`` common trading
    days. Zero benchmark variance yields None (no division by zero). Never raises.
    """
    if not benchmark_bars:
        return BenchmarkMetrics()
    sym_by_date = {b.trade_date: b.close for b in symbol_bars if b.close > 0}
    bench_by_date = {b.trade_date: b.close for b in benchmark_bars if b.close > 0}
    common_dates = sorted(set(sym_by_date) & set(bench_by_date))
    if len(common_dates) < max(2, min_overlap):
        return BenchmarkMetrics()
    sym_closes = [sym_by_date[d] for d in common_dates]
    bench_closes = [bench_by_date[d] for d in common_dates]
    sym_ret = _daily_returns(sym_closes)
    bench_ret = _daily_returns(bench_closes)
    m = len(sym_ret)
    if m < 2:
        return BenchmarkMetrics()
    b_mean = _mean(bench_ret)
    var_b = sum((b - b_mean) ** 2 for b in bench_ret) / m
    correlation = _pearson(sym_ret, bench_ret)
    if var_b <= 0:
        # Degenerate benchmark (constant) -> beta/alpha undefined, correlation undefined.
        return BenchmarkMetrics(
            beta=None, correlation=None, alpha_annualized=None, window_days=len(common_dates)
        )
    s_mean = _mean(sym_ret)
    cov = sum((s - s_mean) * (b - b_mean) for s, b in zip(sym_ret, bench_ret, strict=True)) / m
    beta = round(cov / var_b, 3)
    # Simplified annualized alpha: mean(s - beta * b) * 252.
    alpha = round(
        _mean([s - beta * b for s, b in zip(sym_ret, bench_ret, strict=True)])
        * TRADING_DAYS_PER_YEAR,
        4,
    )
    return BenchmarkMetrics(
        beta=beta,
        correlation=correlation,
        alpha_annualized=alpha,
        window_days=len(common_dates),
    )


def compute_ma_alignment(
    closes: Sequence[float],
) -> tuple[str | None, float | None, float | None, float | None, float | None]:
    ma5 = _sma(closes, 5)
    ma10 = _sma(closes, 10)
    ma20 = _sma(closes, 20)
    ma60 = _sma(closes, 60)
    if ma5 is None or ma10 is None or ma20 is None:
        return None, ma5, ma10, ma20, ma60
    if ma60 is not None and ma5 > ma10 > ma20 > ma60:
        return "bullish", ma5, ma10, ma20, ma60
    if ma60 is not None and ma5 < ma10 < ma20 < ma60:
        return "bearish", ma5, ma10, ma20, ma60
    if ma5 > ma20 and ma10 > ma20:
        return "bullish", ma5, ma10, ma20, ma60
    if ma5 < ma20 and ma10 < ma20:
        return "bearish", ma5, ma10, ma20, ma60
    return "mixed", ma5, ma10, ma20, ma60


def compute_rsi(closes: Sequence[float], period: int = 14) -> float | None:
    if period < 1 or len(closes) < period + 1:
        return None
    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

    def _rsi(g: float, l: float) -> float:  # noqa: E741
        if l == 0.0:
            return 100.0 if g > 0 else 50.0
        rs = g / l
        return 100.0 - (100.0 / (1.0 + rs))

    return round(_rsi(avg_gain, avg_loss), 2)


def compute_bollinger_position(
    closes: Sequence[float], window: int = 20, num_std: float = 2.0
) -> float | None:
    """Where the last close sits in the ±num_std band: 0 = lower band, 1 = upper band."""
    if window < 1 or len(closes) < window:
        return None
    sample = list(closes[-window:])
    mid = sum(sample) / window
    variance = sum((c - mid) ** 2 for c in sample) / window
    std = math.sqrt(variance)
    if std <= 0:
        return 0.5
    upper = mid + num_std * std
    lower = mid - num_std * std
    span = upper - lower
    if span <= 0:
        return 0.5
    pos = (closes[-1] - lower) / span
    return round(max(0.0, min(1.0, pos)), 3)


def compute_trend_score(closes: Sequence[float]) -> float | None:
    """Bounded -100~100 heuristic combining MA alignment, momentum and RSI tilt."""
    if len(closes) < 5:
        return None
    score = 0.0
    ma5, ma10, ma20 = _sma(closes, 5), _sma(closes, 10), _sma(closes, 20)
    if ma5 is not None and ma20 is not None and ma20 > 0:
        score += max(-40.0, min(40.0, (ma5 - ma20) / ma20 * 100 * 4))
    if ma10 is not None and ma20 is not None and ma20 > 0:
        score += max(-20.0, min(20.0, (ma10 - ma20) / ma20 * 100 * 2))
    if len(closes) >= 21 and closes[-21] > 0:
        mom20 = (closes[-1] - closes[-21]) / closes[-21] * 100
        score += max(-30.0, min(30.0, mom20 * 2))
    rsi = compute_rsi(closes, 14)
    if rsi is not None:
        score += max(-10.0, min(10.0, (rsi - 50.0) / 5.0))
    return round(max(-100.0, min(100.0, score)), 2)


def compute_symbol_analytics(
    symbol: str,
    bars: Sequence[AnalyticsBar],
    *,
    benchmark_closes: Sequence[float] | None = None,
    benchmark_bars: Sequence[AnalyticsBar] | None = None,
    benchmark_symbol: str | None = None,
    min_benchmark_overlap: int = DEFAULT_MIN_BENCHMARK_OVERLAP,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
) -> SymbolAnalytics:
    """Compute a deterministic analytics snapshot from ascending trusted bars.

    When ``benchmark_bars`` is supplied, benchmark-relative metrics (beta / correlation /
    annualized alpha / window) are computed by strict trade-date inner join; unavailable
    inputs yield ``None`` and never raise.
    """
    ordered = sorted(bars, key=lambda b: b.trade_date)
    closes = [b.close for b in ordered if b.close > 0]
    if not closes:
        return SymbolAnalytics(symbol=symbol)
    as_of = ordered[-1].trade_date if ordered else None
    alignment, ma5, ma10, ma20, ma60 = compute_ma_alignment(closes)
    bench = (
        compute_benchmark_metrics(ordered, benchmark_bars, min_overlap=min_benchmark_overlap)
        if benchmark_bars is not None
        else BenchmarkMetrics()
    )
    result = SymbolAnalytics(
        symbol=symbol,
        as_of_date=as_of,
        bar_count=len(closes),
        last_close=round(closes[-1], 4),
        annualized_volatility_pct=compute_volatility_pct(closes),
        beta=bench.beta if benchmark_bars is not None else compute_beta(closes, benchmark_closes),
        sharpe_ratio=compute_sharpe(closes, risk_free_rate=risk_free_rate),
        max_drawdown_pct=compute_max_drawdown_pct(closes),
        ma_alignment=alignment,
        ma5=ma5,
        ma10=ma10,
        ma20=ma20,
        ma60=ma60,
        rsi_14=compute_rsi(closes, 14),
        bollinger_position=compute_bollinger_position(closes),
        trend_score=compute_trend_score(closes),
        benchmark_symbol=benchmark_symbol,
        alpha_annualized=bench.alpha_annualized,
        correlation_to_benchmark=bench.correlation,
        benchmark_window_days=bench.window_days,
    )
    result.metrics = result.to_metrics_json()
    return result


# ---- F05: snapshot diff (pure, DB-free) ----

DIFF_METRIC_KEYS: tuple[tuple[str, str], ...] = (
    ("trend_score", "trend_score"),
    ("sharpe", "sharpe_ratio"),
    ("annualized_volatility", "annualized_volatility_pct"),
    ("max_drawdown", "max_drawdown_pct"),
    ("beta", "beta"),
    ("rsi", "rsi_14"),
)


def compute_snapshot_diff(
    before: dict[str, Any] | None, after: dict[str, Any] | None
) -> dict[str, float | None]:
    """Compute per-metric ``after - before``; None on either side yields None (safe)."""
    if not before or not after:
        return {name: None for name, _ in DIFF_METRIC_KEYS}
    deltas: dict[str, float | None] = {}
    for name, key in DIFF_METRIC_KEYS:
        b = before.get(key)
        a = after.get(key)
        if (
            b is None
            or a is None
            or not isinstance(b, (int, float))
            or not isinstance(a, (int, float))
        ):
            deltas[name] = None
        else:
            deltas[name] = round(float(a) - float(b), 4)
    return deltas
