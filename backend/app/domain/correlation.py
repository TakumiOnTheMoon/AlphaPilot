"""Phase R-3: pure-function Pearson correlation matrix over aligned daily returns.

Inputs are per-security close series keyed by trade date. Dates are strictly aligned to
the intersection of valid (finite, > 0) closes across all symbols, then the most recent
``window + 1`` dates are used to derive ``window`` daily simple returns. Pairwise Pearson
correlations return ``None`` when variance/denominator is zero; no I/O, no network.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

MIN_CORRELATION_SYMBOLS = 2
MAX_CORRELATION_SYMBOLS = 15
MAX_CORRELATION_WINDOW = 500
HIGH_CORRELATION_THRESHOLD = 0.7
EPS = 1e-12


@dataclass(frozen=True)
class CorrelationSeries:
    security_id: int
    code: str | None = None
    name: str | None = None
    closes_by_date: Mapping[date, float] = field(default_factory=dict)


@dataclass(frozen=True)
class CorrelationSymbol:
    security_id: int
    code: str | None = None
    name: str | None = None


@dataclass(frozen=True)
class CorrelationPair:
    a_security_id: int
    b_security_id: int
    a_code: str | None
    b_code: str | None
    correlation: float


@dataclass
class CorrelationResult:
    window: int
    symbols: list[CorrelationSymbol]
    matrix: list[list[float | None]]
    common_dates: int = 0
    returns_used: int = 0
    start_date: date | None = None
    end_date: date | None = None
    insufficient_data: bool = True
    high_correlation_pairs: list[CorrelationPair] = field(default_factory=list)


def pearson_correlation(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Pairwise Pearson r; returns None when lengths differ or variance is zero."""
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=False))
    var_x = sum((x - mean_x) ** 2 for x in xs)
    var_y = sum((y - mean_y) ** 2 for y in ys)
    if var_x <= EPS or var_y <= EPS:
        return None
    corr = cov / math.sqrt(var_x * var_y)
    return round(max(-1.0, min(1.0, corr)), 4)


def _valid_dates(series: CorrelationSeries) -> set[date]:
    valid: set[date] = set()
    for day, raw_close in series.closes_by_date.items():
        try:
            close = float(raw_close)
        except (TypeError, ValueError):
            continue
        if math.isfinite(close) and close > 0:
            valid.add(day)
    return valid


def compute_correlation_matrix(
    series: Sequence[CorrelationSeries], *, window: int = 60
) -> CorrelationResult:
    """Compute a symmetric Pearson correlation matrix over aligned daily returns."""
    count = len(series)
    if not (MIN_CORRELATION_SYMBOLS <= count <= MAX_CORRELATION_SYMBOLS):
        raise ValueError(
            f"相关性矩阵标的数量必须在 {MIN_CORRELATION_SYMBOLS}~{MAX_CORRELATION_SYMBOLS} 之间"
        )
    if not (2 <= window <= MAX_CORRELATION_WINDOW):
        raise ValueError(f"window 必须在 2~{MAX_CORRELATION_WINDOW} 之间")

    symbols = [
        CorrelationSymbol(security_id=s.security_id, code=s.code, name=s.name) for s in series
    ]
    valid_sets = [_valid_dates(s) for s in series]
    common = set.intersection(*valid_sets) if valid_sets else set()
    ordered_dates = sorted(common)
    selected = ordered_dates[-(window + 1) :] if ordered_dates else []
    returns_used = max(0, len(selected) - 1)
    matrix: list[list[float | None]] = [[None for _ in range(count)] for _ in range(count)]
    result = CorrelationResult(
        window=window,
        symbols=symbols,
        matrix=matrix,
        common_dates=len(selected),
        returns_used=returns_used,
        start_date=selected[0] if selected else None,
        end_date=selected[-1] if selected else None,
        insufficient_data=True,
    )
    if returns_used < 2:
        return result

    returns_by_series: list[list[float]] = []
    for item in series:
        closes = [float(item.closes_by_date[day]) for day in selected]
        returns_by_series.append(
            [(closes[i] - closes[i - 1]) / closes[i - 1] for i in range(1, len(closes))]
        )
    for i in range(count):
        matrix[i][i] = 1.0
    high_pairs: list[CorrelationPair] = []
    for i in range(count):
        for j in range(i + 1, count):
            corr = pearson_correlation(returns_by_series[i], returns_by_series[j])
            matrix[i][j] = corr
            matrix[j][i] = corr
            if corr is not None and corr > HIGH_CORRELATION_THRESHOLD:
                high_pairs.append(
                    CorrelationPair(
                        a_security_id=symbols[i].security_id,
                        b_security_id=symbols[j].security_id,
                        a_code=symbols[i].code,
                        b_code=symbols[j].code,
                        correlation=corr,
                    )
                )
    high_pairs.sort(key=lambda pair: (-pair.correlation, pair.a_security_id, pair.b_security_id))
    result.high_correlation_pairs = high_pairs
    result.insufficient_data = False
    return result


@dataclass(frozen=True)
class CorrelationMatrixSummary:
    avg_pairwise_corr: float | None = None
    max_pair: dict[str, Any] | None = None
    min_pair: dict[str, Any] | None = None
    overlap_days: int = 0


@dataclass(frozen=True)
class CorrelationMatrixAnalysis:
    symbols: list[str]
    matrix: list[list[float | None]]
    summary: CorrelationMatrixSummary
    overlap_days: int = 0
    min_overlap: int = 20


def compute_correlation_analysis(
    returns_by_symbol: Mapping[str, Mapping[date, float]],
    *,
    min_overlap: int = 20,
    ordered_symbols: Sequence[str] | None = None,
) -> CorrelationMatrixAnalysis:
    """Pairwise Pearson correlation over date-aligned daily returns with safe degradation.

    Diagonal is always 1.0. Any cell with fewer than ``min_overlap`` common dates or zero
    variance returns ``None`` — never raises ``ZeroDivisionError``.
    """
    labels = list(ordered_symbols) if ordered_symbols else list(returns_by_symbol.keys())
    count = len(labels)
    date_sets = [
        {d for d, v in returns_by_symbol.get(label, {}).items() if math.isfinite(float(v))}
        for label in labels
    ]
    overlap_days = len(set.intersection(*date_sets)) if date_sets else 0
    matrix: list[list[float | None]] = [[None for _ in range(count)] for _ in range(count)]
    for i in range(count):
        matrix[i][i] = 1.0
    valid_pairs: list[tuple[str, str, float]] = []
    for i in range(count):
        for j in range(i + 1, count):
            common_dates = sorted(date_sets[i] & date_sets[j])
            if len(common_dates) < min_overlap:
                continue
            left = returns_by_symbol[labels[i]]
            right = returns_by_symbol[labels[j]]
            corr = pearson_correlation(
                [float(left[d]) for d in common_dates],
                [float(right[d]) for d in common_dates],
            )
            matrix[i][j] = corr
            matrix[j][i] = corr
            if corr is not None:
                valid_pairs.append((labels[i], labels[j], corr))

    avg_corr = round(sum(p[2] for p in valid_pairs) / len(valid_pairs), 4) if valid_pairs else None
    best = max(valid_pairs, key=lambda p: p[2]) if valid_pairs else None
    worst = min(valid_pairs, key=lambda p: p[2]) if valid_pairs else None
    summary = CorrelationMatrixSummary(
        avg_pairwise_corr=avg_corr,
        max_pair=({"a": best[0], "b": best[1], "correlation": best[2]} if best else None),
        min_pair=({"a": worst[0], "b": worst[1], "correlation": worst[2]} if worst else None),
        overlap_days=overlap_days,
    )
    return CorrelationMatrixAnalysis(
        symbols=labels,
        matrix=matrix,
        summary=summary,
        overlap_days=overlap_days,
        min_overlap=min_overlap,
    )
