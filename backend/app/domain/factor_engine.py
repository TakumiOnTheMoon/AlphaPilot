"""A10: pure-Python cross-sectional multi-factor scoring engine (no heavy dependencies).

Standard factors: ``trend_score``, ``sharpe``, ``annualized_volatility`` (lower better),
``max_drawdown`` (lower better), ``alpha``, ``signal_confluence`` (F07 5-strategy long count).
Missing values are excluded from cross-sectional normalization; the affected weight is
renormalized across available factors. Z-Score winsorizes to [-3, 3].
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

EPS = 1e-12


@dataclass(frozen=True)
class FactorDefinition:
    name: str
    label: str
    higher_is_better: bool


FACTOR_DEFINITIONS: dict[str, FactorDefinition] = {
    "trend_score": FactorDefinition("trend_score", "趋势评分", True),
    "sharpe": FactorDefinition("sharpe", "夏普比率", True),
    "annualized_volatility": FactorDefinition("annualized_volatility", "年化波动率", False),
    "max_drawdown": FactorDefinition("max_drawdown", "最大回撤", False),
    "alpha": FactorDefinition("alpha", "年化 Alpha", True),
    "signal_confluence": FactorDefinition("signal_confluence", "5策略多头共振", True),
}
FACTOR_NAMES: tuple[str, ...] = tuple(FACTOR_DEFINITIONS.keys())
DEFAULT_ENGINE_WEIGHTS: dict[str, float] = dict.fromkeys(FACTOR_NAMES, 1.0)
ALLOWED_FILTER_KEYS = frozenset({"min_sharpe", "max_drawdown", "max_rsi", "min_confluence"})

FACTOR_ENGINE_NOTE = (
    "多因子截面评分：Z-Score（含 ±3 截断）或 Min-Max 标准化，缺失因子自动重归一化权重；"
    "仅基于已入库历史数据做研究辅助，不构成投资建议，不写账本、不触发交易。"
)


def _finite(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def normalize_engine_weights(weights: Mapping[str, Any] | None = None) -> dict[str, float]:
    """Validate non-negative finite weights over the standard factor whitelist."""
    raw = dict(DEFAULT_ENGINE_WEIGHTS) if weights is None else dict(weights)
    unknown = set(raw) - set(FACTOR_NAMES)
    if unknown:
        raise ValueError(f"不支持的因子: {', '.join(sorted(unknown))}")
    parsed: dict[str, float] = {}
    for name in FACTOR_NAMES:
        value = _finite(raw.get(name, 0.0))
        if value is None:
            raise ValueError(f"因子 {name} 权重必须是有限数字")
        if value < 0:
            raise ValueError(f"因子 {name} 权重不能为负")
        parsed[name] = value
    total = sum(parsed.values())
    if total <= EPS:
        raise ValueError("因子权重总和必须大于 0")
    return {name: parsed[name] / total for name in FACTOR_NAMES}


def normalize_factor_values(
    values: Sequence[Any],
    method: str = "zscore",
    higher_is_better: bool = True,
) -> list[float | None]:
    """Cross-sectional normalization with safe missing/zero-variance handling."""
    if method not in ("zscore", "minmax"):
        raise ValueError(f"不支持的标准化方式: {method}")
    parsed = [_finite(v) for v in values]
    valid = [v for v in parsed if v is not None]
    if not valid:
        return [None for _ in parsed]
    mean = sum(valid) / len(valid)
    stdev = statistics.pstdev(valid) if len(valid) >= 2 else 0.0
    low = min(valid)
    high = max(valid)
    out: list[float | None] = []
    for value in parsed:
        if value is None:
            out.append(None)
            continue
        if method == "zscore":
            score = 0.0 if stdev <= EPS else (value - mean) / stdev
            score = max(-3.0, min(3.0, score))  # winsorize
        else:
            score = 0.0 if high - low <= EPS else (value - low) / (high - low)
        if not higher_is_better:
            score = -score
        out.append(round(score, 4))
    return out


def normalize_filters(filters: Mapping[str, Any] | None) -> dict[str, float]:
    """Validate optional hard-filter thresholds (whitelist only)."""
    if not filters:
        return {}
    unknown = set(filters) - ALLOWED_FILTER_KEYS
    if unknown:
        raise ValueError(f"不支持的过滤条件: {', '.join(sorted(unknown))}")
    parsed: dict[str, float] = {}
    for key, raw in filters.items():
        if raw is None:
            continue
        value = _finite(raw)
        if value is None:
            raise ValueError(f"过滤条件 {key} 必须是有限数字")
        parsed[key] = value
    return parsed


def _row_factors(row: Mapping[str, Any]) -> dict[str, Any]:
    nested = row.get("factors")
    if isinstance(nested, Mapping):
        return dict(nested)
    return {name: row.get(name) for name in FACTOR_NAMES}


def passes_filters(row: Mapping[str, Any], filters: Mapping[str, float]) -> bool:
    """Strict hard filters: a missing required value fails the filter."""
    factors = _row_factors(row)
    if "min_sharpe" in filters:
        val = _finite(factors.get("sharpe"))
        if val is None or val < filters["min_sharpe"]:
            return False
    if "max_drawdown" in filters:
        val = _finite(factors.get("max_drawdown"))
        if val is None or val > filters["max_drawdown"]:
            return False
    if "max_rsi" in filters:
        val = _finite(row.get("rsi") if "rsi" in row else factors.get("rsi"))
        if val is None or val > filters["max_rsi"]:
            return False
    if "min_confluence" in filters:
        val = _finite(factors.get("signal_confluence"))
        if val is None or val < filters["min_confluence"]:
            return False
    return True


@dataclass
class FactorEngineResult:
    scored_rows: list[dict[str, Any]] = field(default_factory=list)
    filtered_out_count: int = 0
    factor_coverage: dict[str, float] = field(default_factory=dict)
    weights: dict[str, float] = field(default_factory=dict)
    normalization: str = "zscore"
    filters: dict[str, float] = field(default_factory=dict)
    note: str = FACTOR_ENGINE_NOTE


def score_universe(
    rows: Sequence[Mapping[str, Any]],
    weights: Mapping[str, Any] | None = None,
    normalization: str = "zscore",
    filters: Mapping[str, Any] | None = None,
) -> FactorEngineResult:
    """Score a cross-section of rows with normalized factor scores and hard filters."""
    norm_weights = normalize_engine_weights(weights)
    norm_filters = normalize_filters(filters)
    if normalization not in ("zscore", "minmax"):
        raise ValueError(f"不支持的标准化方式: {normalization}")
    total = len(rows)
    normalized_by_factor: dict[str, list[float | None]] = {}
    for factor in FACTOR_NAMES:
        definition = FACTOR_DEFINITIONS[factor]
        normalized_by_factor[factor] = normalize_factor_values(
            [_finite(_row_factors(row).get(factor)) for row in rows],
            method=normalization,
            higher_is_better=definition.higher_is_better,
        )
    coverage = {
        factor: round(sum(1 for v in normalized_by_factor[factor] if v is not None) / total, 4)
        if total > 0
        else 0.0
        for factor in FACTOR_NAMES
    }
    scored: list[dict[str, Any]] = []
    filtered_out = 0
    for idx, row in enumerate(rows):
        raw_factors = _row_factors(row)
        breakdown: dict[str, dict[str, Any]] = {}
        weighted_sum = 0.0
        weight_sum = 0.0
        for factor in FACTOR_NAMES:
            raw = _finite(raw_factors.get(factor))
            std = normalized_by_factor[factor][idx]
            weight = norm_weights[factor]
            breakdown[factor] = {"raw": raw, "score": std, "weight": round(weight, 6)}
            if std is not None and weight > 0:
                weighted_sum += std * weight
                weight_sum += weight
        total_score = round(weighted_sum / weight_sum, 4) if weight_sum > EPS else 0.0
        passed = passes_filters(row, norm_filters)
        if not passed:
            filtered_out += 1
        scored.append(
            {
                "symbol": str(row.get("symbol", "")),
                "code": row.get("code"),
                "name": row.get("name"),
                "total_score": total_score,
                "passed_filters": passed,
                "factor_breakdown": breakdown,
                "rsi": _finite(row.get("rsi") if "rsi" in row else raw_factors.get("rsi")),
                "rank": None,
            }
        )
    passing = [r for r in scored if r["passed_filters"]]
    passing.sort(key=lambda r: (-r["total_score"], r["symbol"]))
    for rank, row in enumerate(passing, start=1):
        row["rank"] = rank
    return FactorEngineResult(
        scored_rows=scored,
        filtered_out_count=filtered_out,
        factor_coverage=coverage,
        weights=norm_weights,
        normalization=normalization,
        filters=norm_filters,
    )


def compute_factor_quantile_validation(
    scored_rows: Sequence[Mapping[str, Any]],
    *,
    min_symbols: int = 6,
) -> dict[str, Any]:
    """Split scored rows into Top/Mid/Bottom groups and compute spread diagnostics."""
    passing = [r for r in scored_rows if r.get("passed_filters", True)]
    pool = passing if passing else list(scored_rows)
    pool = sorted(
        [r for r in pool if r.get("total_score") is not None],
        key=lambda r: (-float(r["total_score"]), str(r.get("symbol", ""))),
    )
    if len(pool) < min_symbols:
        return {
            "has_validation": False,
            "reason": f"有效标的仅 {len(pool)} 只（需 ≥ {min_symbols} 只），暂不做 Top/Mid/Bottom 分组验证",
            "total_symbols": len(pool),
            "groups": [],
            "top_vs_bottom_spread_pct": None,
        }
    third = len(pool) // 3
    slices = [
        ("Top", pool[:third]),
        ("Mid", pool[third : len(pool) - third]),
        ("Bottom", pool[len(pool) - third :]),
    ]
    groups: list[dict[str, Any]] = []
    for name, items in slices:
        returns: list[float] = [
            v for r in items if (v := _finite(r.get("recent_return_pct"))) is not None
        ]
        sharpes: list[float] = [
            v
            for r in items
            if (v := _finite((r.get("factor_breakdown") or {}).get("sharpe", {}).get("raw")))
            is not None
        ]
        drawdowns: list[float] = [
            v
            for r in items
            if (v := _finite((r.get("factor_breakdown") or {}).get("max_drawdown", {}).get("raw")))
            is not None
        ]
        groups.append(
            {
                "group": name,
                "count": len(items),
                "symbols": [str(r.get("symbol", "")) for r in items],
                "avg_return_pct": round(sum(returns) / len(returns), 4) if returns else None,
                "avg_sharpe": round(sum(sharpes) / len(sharpes), 4) if sharpes else None,
                "avg_drawdown_pct": round(sum(drawdowns) / len(drawdowns), 4)
                if drawdowns
                else None,
            }
        )
    top_ret = groups[0]["avg_return_pct"]
    bottom_ret = groups[-1]["avg_return_pct"]
    spread = (
        round(top_ret - bottom_ret, 4) if top_ret is not None and bottom_ret is not None else None
    )
    return {
        "has_validation": True,
        "reason": None,
        "total_symbols": len(pool),
        "groups": groups,
        "top_vs_bottom_spread_pct": spread,
    }


def _average_ranks(values: Sequence[float]) -> list[float]:
    """1-based average ranks with tie handling."""
    order = sorted(range(len(values)), key=lambda i: (values[i], i))
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        avg = (i + 1 + j) / 2.0
        for k in range(i, j):
            ranks[order[k]] = avg
        i = j
    return ranks


def compute_spearman_rank_ic(
    factor_values: Sequence[float | None],
    forward_returns: Sequence[float | None],
) -> float | None:
    """Spearman rank correlation with average ranks; returns None on insufficient/zero variance."""
    pairs = [
        (float(f), float(r))
        for f, r in zip(factor_values, forward_returns, strict=False)
        if f is not None
        and r is not None
        and not isinstance(f, bool)
        and not isinstance(r, bool)
        and math.isfinite(float(f))
        and math.isfinite(float(r))
    ]
    if len(pairs) < 3:
        return None
    fx = [p[0] for p in pairs]
    fy = [p[1] for p in pairs]
    if statistics.pstdev(fx) <= EPS or statistics.pstdev(fy) <= EPS:
        return None
    rx = _average_ranks(fx)
    ry = _average_ranks(fy)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((rx[i] - mx) * (ry[i] - my) for i in range(len(pairs)))
    den = math.sqrt(sum((v - mx) ** 2 for v in rx) * sum((v - my) ** 2 for v in ry))
    return round(num / den, 6) if den > EPS else None


def compute_factor_ic_summary(
    rows: Sequence[Mapping[str, Any]],
    *,
    forward_returns_key: str = "fwd_return_20d",
) -> dict[str, Any]:
    """Rank IC, |IC| and sample coverage for the 6 canonical factors."""
    if not rows:
        return {"has_ic": False, "reason": "无有效样本", "factors": []}
    fwd = [row.get(forward_returns_key) for row in rows]
    factors: list[dict[str, Any]] = []
    for name in FACTOR_NAMES:
        vals = [
            (row.get("factor_breakdown") or {}).get(name, {}).get("raw")
            if isinstance(row.get("factor_breakdown"), Mapping)
            else row.get(name)
            for row in rows
        ]
        ic = compute_spearman_rank_ic(vals, fwd)
        valid = sum(
            1
            for f, r in zip(vals, fwd, strict=False)
            if f is not None
            and r is not None
            and isinstance(f, (int, float))
            and math.isfinite(float(f))
        )
        higher_is_better = FACTOR_DEFINITIONS[name].higher_is_better
        if ic is None:
            verdict = "weak"
        elif ic >= 0.05 if higher_is_better else ic <= -0.05:
            verdict = "effective"
        elif ic <= -0.05 if higher_is_better else ic >= 0.05:
            verdict = "reversed"
        else:
            verdict = "weak"
        factors.append(
            {
                "factor": name,
                "label": FACTOR_DEFINITIONS[name].label,
                "rank_ic": ic,
                "ic_abs": round(abs(ic), 6) if ic is not None else None,
                "sample_count": valid,
                "coverage_pct": round(valid / len(rows) * 100.0, 2),
                "verdict": verdict,
            }
        )
    return {
        "has_ic": True,
        "forward_returns_key": forward_returns_key,
        "total_symbols": len(rows),
        "factors": factors,
        "notice": "Rank IC 为历史截面秩相关诊断，仅研究辅助；样本较少或因子缺失时返回 weak。",
    }
