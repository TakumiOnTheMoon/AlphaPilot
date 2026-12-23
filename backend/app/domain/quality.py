"""Data-quality validator and temporal-semantics checker (ADR-0004/0005)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from app.providers.contracts import BarDTO


@dataclass
class QualityIssue:
    code: str
    message: str
    severity: str = "error"  # error | warning


@dataclass
class QualityResult:
    issues: list[QualityIssue] = field(default_factory=list)

    @property
    def is_ok(self) -> bool:
        return not any(i.severity == "error" for i in self.issues)

    @property
    def status(self) -> str:
        if not self.issues:
            return "ok"
        if any(i.severity == "error" for i in self.issues):
            return "suspicious"
        return "partial"


class DataQualityValidator:
    """Minimum viable quality rules for market bars."""

    def validate_bar(self, bar: BarDTO) -> QualityResult:
        issues: list[QualityIssue] = []
        prices = (bar.open, bar.high, bar.low, bar.close)

        # 1. Non-negative prices and volume/amount
        if any(p is None or p < 0 for p in prices):
            issues.append(QualityIssue("negative_price", "price must be non-negative"))
        if bar.volume < 0 or bar.amount < 0:
            issues.append(QualityIssue("negative_volume", "volume/amount must be non-negative"))

        # 2. OHLC self-consistency
        if not (bar.low <= bar.high):
            issues.append(QualityIssue("ohlc_invalid", "low must be <= high"))
        if any(p is not None for p in prices):
            if not (bar.low <= min(bar.open, bar.close) and bar.high >= max(bar.open, bar.close)):
                issues.append(
                    QualityIssue("ohlc_range_invalid", "open/close must be within [low,high]")
                )

        # 3. Temporal semantics (ADR-0004): disclosed_at must not precede business_time
        if bar.disclosed_at is not None and bar.business_time is not None:
            disclosed_date = bar.disclosed_at.date()
            if disclosed_date < bar.business_time:
                issues.append(
                    QualityIssue("disclosed_before_business", "disclosed_at precedes business_time")
                )

        # 4. Reflection of provider-flagged issues
        for flag in bar.quality_flags:
            issues.append(QualityIssue(flag, f"provider flagged: {flag}", severity="warning"))

        return QualityResult(issues=issues)

    def validate_bars(self, bars: list[BarDTO]) -> list[tuple[BarDTO, QualityResult]]:
        return [(b, self.validate_bar(b)) for b in bars]


def is_point_in_time_available(
    disclosed_at: datetime | None, business_time: date, as_of: datetime
) -> bool:
    """ADR-0004: a record is usable at `as_of` only if it was actually disclosed by then.

    If `disclosed_at` is unknown, we must not treat it as strictly reliable.
    """
    if disclosed_at is None:
        return False
    return disclosed_at <= as_of and business_time <= as_of.date()
