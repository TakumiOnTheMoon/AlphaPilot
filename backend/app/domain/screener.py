"""Phase O: pure-function stock screener filtering/sorting/score (DB-free, deterministic)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ScreenerCandidate:
    security_id: int
    code: str
    name: str
    board_type: str
    is_st: bool
    industry: str | None
    latest_close: float | None
    latest_trade_date: date | None
    change_pct: float | None
    momentum_pct: float | None
    ma20: float | None
    above_ma20: bool | None
    volume: float | None
    score: float | None
    quality_status: str | None


SORT_KEYS = frozenset({"change_pct", "momentum_pct", "close", "score"})


def screen_score(
    change_pct: float | None, momentum_pct: float | None, above_ma20: bool | None
) -> float | None:
    """Simple deterministic composite score (0-100) for sorting; not a recommendation."""
    if change_pct is None and momentum_pct is None and above_ma20 is None:
        return None
    parts = [
        50.0 + (change_pct or 0.0) * 2,
        50.0 + (momentum_pct or 0.0),
        60.0 if above_ma20 else 40.0,
    ]
    return round(sum(parts) / len(parts), 2)


def _sort_value(item: ScreenerCandidate, key: str) -> float | None:
    if key == "close":
        return item.latest_close
    if key == "momentum_pct":
        return item.momentum_pct
    if key == "score":
        return item.score
    return item.change_pct


def sort_candidates(
    items: Sequence[ScreenerCandidate], *, sort: str = "change_pct", order: str = "desc"
) -> list[ScreenerCandidate]:
    """Sort by a whitelisted key; items with a missing value always sink to the end."""
    key = sort if sort in SORT_KEYS else "change_pct"
    reverse = order.lower() != "asc"
    with_value = [i for i in items if _sort_value(i, key) is not None]
    without_value = [i for i in items if _sort_value(i, key) is None]
    with_value.sort(key=lambda i: _sort_value(i, key) or 0.0, reverse=reverse)
    return with_value + without_value


def paginate(
    items: Sequence[ScreenerCandidate], *, limit: int, offset: int
) -> list[ScreenerCandidate]:
    start = max(0, offset)
    return list(items[start : start + max(0, limit)])
