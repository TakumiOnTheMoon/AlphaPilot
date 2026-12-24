"""Phase R-1: pure-function cross-sectional multi-factor scoring (DB-free, deterministic).

Factors (higher score always means more attractive on that dimension):
- ``momentum``: 20-day and 60-day price returns.
- ``trend``: close deviation from MA20 and MA60.
- ``volume``: 5-day average volume / 20-day average volume.
- ``low_volatility``: reverse-scored 20-day annualized volatility (lower vol -> higher score).

Cross-sectional values are converted to 0~100 percentile ranks. Missing values get the
neutral score 50 and never raise. Weights are validated (no negatives, total > 0) and
normalized automatically. Results are research aids only, not trading recommendations.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

TRADING_DAYS_PER_YEAR = 252
NEUTRAL_SCORE = 50.0
FACTOR_NAMES = ("momentum", "trend", "volume", "low_volatility")
DEFAULT_FACTOR_WEIGHTS: dict[str, float] = {
    "momentum": 25.0,
    "trend": 25.0,
    "volume": 25.0,
    "low_volatility": 25.0,
}

FACTOR_NOTE = (
    "多因子横截面评分为 0~100 分位排名（缺失值按中性 50 分处理），仅基于已入库行情做研究辅助；"
    "不构成投资建议，不触发交易或账本修改。"
)


@dataclass(frozen=True)
class FactorRaw:
    """Raw factor inputs before cross-sectional ranking (percent unless noted)."""

    momentum_20_pct: float | None = None
    momentum_60_pct: float | None = None
    trend_ma20_pct: float | None = None
    trend_ma60_pct: float | None = None
    volume_ratio_5_20: float | None = None
    volatility_20_ann_pct: float | None = None


@dataclass(frozen=True)
class FactorInput:
    """One security's recent price/volume series (ascending by trade date)."""

    security_id: int
    closes: Sequence[float]
    volumes: Sequence[float] = ()
    code: str | None = None
    name: str | None = None


@dataclass(frozen=True)
class FactorScoreRow:
    """Composite + per-factor cross-sectional scores for one security."""

    security_id: int
    code: str | None
    name: str | None
    raw: FactorRaw
    factor_scores: dict[str, float]
    total_score: float
    rank: int = 0


def normalize_factor_weights(
    weights: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """Validate and normalize factor weights (no negatives, total > 0, known keys only)."""
    raw: dict[str, float] = (
        dict(DEFAULT_FACTOR_WEIGHTS) if weights is None else {str(k): v for k, v in weights.items()}
    )
    unknown = set(raw) - set(FACTOR_NAMES)
    if unknown:
        raise ValueError(f"不支持的因子权重字段: {', '.join(sorted(unknown))}")
    parsed: dict[str, float] = {}
    for name in FACTOR_NAMES:
        value = raw.get(name, 0.0)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"因子权重 {name} 必须是数字")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"因子权重 {name} 必须是有限数字")
        if number < 0:
            raise ValueError(f"因子权重 {name} 不能为负数")
        parsed[name] = number
    total = sum(parsed.values())
    if total <= 0:
        raise ValueError("因子权重总和必须大于 0")
    return {name: parsed[name] / total for name in FACTOR_NAMES}


def _pct_change(closes: Sequence[float], days: int) -> float | None:
    if days <= 0 or len(closes) < days + 1:
        return None
    base = float(closes[-(days + 1)])
    last = float(closes[-1])
    if not math.isfinite(base) or not math.isfinite(last) or base <= 0:
        return None
    return round((last - base) / base * 100.0, 4)


def _ma_deviation(closes: Sequence[float], window: int) -> float | None:
    if window <= 0 or len(closes) < window:
        return None
    recent = [float(v) for v in closes[-window:]]
    if any(not math.isfinite(v) or v <= 0 for v in recent):
        return None
    ma = sum(recent) / window
    if ma <= 0:
        return None
    return round((recent[-1] - ma) / ma * 100.0, 4)


def _volume_ratio(volumes: Sequence[float]) -> float | None:
    if len(volumes) < 20:
        return None
    recent = [float(v) for v in volumes[-20:]]
    if any(not math.isfinite(v) or v < 0 for v in recent):
        return None
    avg5 = sum(recent[-5:]) / 5.0
    avg20 = sum(recent) / 20.0
    if avg20 <= 0:
        return None
    return round(avg5 / avg20, 4)


def _annualized_volatility(closes: Sequence[float], window: int = 20) -> float | None:
    if len(closes) < window + 1:
        return None
    recent = [float(v) for v in closes[-(window + 1) :]]
    if any(not math.isfinite(v) or v <= 0 for v in recent):
        return None
    returns = [(recent[i] - recent[i - 1]) / recent[i - 1] for i in range(1, len(recent))]
    if len(returns) < 2:
        return None
    stdev = statistics.stdev(returns)
    return round(stdev * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0, 4)


def compute_raw_factors(
    closes: Sequence[float], volumes: Sequence[float] | None = None
) -> FactorRaw:
    """Compute raw factor values from ascending close/volume series (missing -> None)."""
    closes_list = [float(v) for v in closes]
    volumes_list = [float(v) for v in (volumes or ())]
    return FactorRaw(
        momentum_20_pct=_pct_change(closes_list, 20),
        momentum_60_pct=_pct_change(closes_list, 60),
        trend_ma20_pct=_ma_deviation(closes_list, 20),
        trend_ma60_pct=_ma_deviation(closes_list, 60),
        volume_ratio_5_20=_volume_ratio(volumes_list),
        volatility_20_ann_pct=_annualized_volatility(closes_list, 20),
    )


def percentile_scores(
    values: Sequence[float | None], *, higher_is_better: bool = True
) -> list[float]:
    """Convert a cross-section to 0~100 percentile scores; missing/non-finite -> 50."""
    indexed: list[tuple[int, float]] = []
    for i, value in enumerate(values):
        if value is None:
            continue
        number = float(value)
        if not math.isfinite(number):
            continue
        indexed.append((i, number))
    out = [NEUTRAL_SCORE for _ in values]
    n = len(indexed)
    if n <= 1:
        return out
    ordered = sorted(indexed, key=lambda pair: (pair[1], pair[0]))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and ordered[j + 1][1] == ordered[i][1]:
            j += 1
        avg_rank = (i + j) / 2.0
        for k in range(i, j + 1):
            ranks[k] = avg_rank
        i = j + 1
    for pos, (original_index, _) in enumerate(ordered):
        pct = ranks[pos] / (n - 1) * 100.0
        score = pct if higher_is_better else 100.0 - pct
        out[original_index] = round(score, 2)
    return out


def score_factor_universe(
    inputs: Sequence[FactorInput], weights: Mapping[str, float] | None = None
) -> list[FactorScoreRow]:
    """Score a universe cross-sectionally and return rows sorted by total score/rank."""
    normalized = normalize_factor_weights(weights)
    if not inputs:
        return []
    raw_rows = [compute_raw_factors(item.closes, item.volumes) for item in inputs]

    mom20 = percentile_scores([r.momentum_20_pct for r in raw_rows])
    mom60 = percentile_scores([r.momentum_60_pct for r in raw_rows])
    trend20 = percentile_scores([r.trend_ma20_pct for r in raw_rows])
    trend60 = percentile_scores([r.trend_ma60_pct for r in raw_rows])
    volume_scores = percentile_scores([r.volume_ratio_5_20 for r in raw_rows])
    low_vol_scores = percentile_scores(
        [r.volatility_20_ann_pct for r in raw_rows], higher_is_better=False
    )

    scored: list[FactorScoreRow] = []
    for idx, item in enumerate(inputs):
        factor_scores = {
            "momentum": round((mom20[idx] + mom60[idx]) / 2.0, 2),
            "trend": round((trend20[idx] + trend60[idx]) / 2.0, 2),
            "volume": round(volume_scores[idx], 2),
            "low_volatility": round(low_vol_scores[idx], 2),
        }
        total = round(sum(normalized[name] * factor_scores[name] for name in FACTOR_NAMES), 2)
        scored.append(
            FactorScoreRow(
                security_id=item.security_id,
                code=item.code,
                name=item.name,
                raw=raw_rows[idx],
                factor_scores=factor_scores,
                total_score=total,
            )
        )

    ranked = sorted(scored, key=lambda row: (-row.total_score, row.security_id))
    return [
        FactorScoreRow(
            security_id=row.security_id,
            code=row.code,
            name=row.name,
            raw=row.raw,
            factor_scores=row.factor_scores,
            total_score=row.total_score,
            rank=rank,
        )
        for rank, row in enumerate(ranked, start=1)
    ]
