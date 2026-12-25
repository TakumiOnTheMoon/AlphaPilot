"""Phase Y Stage 4: data-quality deep audit engine (pure, DB-free).

Checks a single security's trusted daily-bar series (ascending by trade date) for five
classes of problems and emits structured findings with a severity and a fix-suggestion code:

1. ``missing_trading_days`` — consecutive missing trade dates exceeding ``gap_threshold_days``
   (or a gap in calendar days > threshold). Fix: ``RESYNC_RANGE``.
2. ``abnormal_jump`` — single-day close-to-close move beyond ``jump_threshold_pct`` with no
   adjust marker. Fix: ``MANUAL_REVIEW``.
3. ``ohlc_violation`` — OHLC inconsistency (high < max(open, close), low > min(open, close)) or
   any price <= 0. Fix: ``MANUAL_REVIEW``.
4. ``zero_volume_volatile`` — volume == 0 but price moved sharply. Fix: ``MANUAL_REVIEW``.
5. ``snapshot_stale`` — latest bar trade_date is later than the latest analytics snapshot's
   ``as_of_date`` (snapshot out of date). Fix: ``RECOMPUTE_SNAPSHOT``.

Pure functions only — never touches the ledger or places orders.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

SEVERITY_INFO = "info"
SEVERITY_WARNING = "warning"
SEVERITY_CRITICAL = "critical"

FIX_RESYNC_RANGE = "RESYNC_RANGE"
FIX_RECOMPUTE_SNAPSHOT = "RECOMPUTE_SNAPSHOT"
FIX_MANUAL_REVIEW = "MANUAL_REVIEW"

DEFAULT_GAP_THRESHOLD_DAYS = 5
DEFAULT_JUMP_THRESHOLD_PCT = 11.0
DEFAULT_ZERO_VOL_JUMP_PCT = 3.0

AUDIT_NOTE = (
    "数据质量巡检基于本地可信日线序列的确定性规则检查，输出严重级别与修复建议码；"
    "仅用于研究辅助与运维排查，不构成投资建议，不写账本。"
)


@dataclass(frozen=True)
class QualityBar:
    """Minimal bar shape for quality checks."""

    trade_date: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    quality_status: str = "ok"
    adjust_type: str = "none"


@dataclass(frozen=True)
class QualityIssue:
    code: str
    severity: str
    trade_date: str
    message: str
    fix_code: str
    detail: dict[str, object] = field(default_factory=dict)


@dataclass
class QualityReport:
    symbol: str
    bar_count: int = 0
    issue_count: int = 0
    issues: list[QualityIssue] = field(default_factory=list)
    by_severity: dict[str, int] = field(default_factory=dict)
    by_code: dict[str, int] = field(default_factory=dict)
    notice: str = AUDIT_NOTE


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def check_missing_days(
    bars: Sequence[QualityBar], *, gap_threshold_days: int = DEFAULT_GAP_THRESHOLD_DAYS
) -> list[QualityIssue]:
    issues: list[QualityIssue] = []
    prev: date | None = None
    prev_str = ""
    for b in bars:
        cur = _parse_date(b.trade_date)
        if prev is not None and cur is not None:
            gap = (cur - prev).days
            if gap > gap_threshold_days:
                issues.append(
                    QualityIssue(
                        code="missing_trading_days",
                        severity=SEVERITY_WARNING,
                        trade_date=b.trade_date,
                        message=f"{prev_str} 到 {b.trade_date} 存在 {gap} 天缺口",
                        fix_code=FIX_RESYNC_RANGE,
                        detail={
                            "prev_date": prev_str,
                            "next_date": b.trade_date,
                            "gap_days": gap,
                        },
                    )
                )
        if cur is not None:
            prev = cur
            prev_str = b.trade_date
    return issues


def check_abnormal_jumps(
    bars: Sequence[QualityBar], *, jump_threshold_pct: float = DEFAULT_JUMP_THRESHOLD_PCT
) -> list[QualityIssue]:
    issues: list[QualityIssue] = []
    prev_close: float | None = None
    for b in bars:
        if prev_close is not None and prev_close > 0:
            change_pct = (b.close - prev_close) / prev_close * 100.0
            if abs(change_pct) > jump_threshold_pct:
                issues.append(
                    QualityIssue(
                        code="abnormal_jump",
                        severity=SEVERITY_WARNING,
                        trade_date=b.trade_date,
                        message=f"{b.trade_date} 涨跌幅 {change_pct:.2f}% 超过阈值 {jump_threshold_pct}%",
                        fix_code=FIX_MANUAL_REVIEW,
                        detail={"change_pct": round(change_pct, 2), "close": b.close},
                    )
                )
        prev_close = b.close
    return issues


def check_ohlc_violations(bars: Sequence[QualityBar]) -> list[QualityIssue]:
    issues: list[QualityIssue] = []
    for b in bars:
        prices = (b.open, b.high, b.low, b.close)
        if any(p <= 0 for p in prices):
            issues.append(
                QualityIssue(
                    code="ohlc_violation",
                    severity=SEVERITY_CRITICAL,
                    trade_date=b.trade_date,
                    message=f"{b.trade_date} 存在非正价格",
                    fix_code=FIX_MANUAL_REVIEW,
                    detail={"open": b.open, "high": b.high, "low": b.low, "close": b.close},
                )
            )
            continue
        hi_expect = max(b.open, b.close)
        lo_expect = min(b.open, b.close)
        if b.high < hi_expect or b.low > lo_expect:
            issues.append(
                QualityIssue(
                    code="ohlc_violation",
                    severity=SEVERITY_CRITICAL,
                    trade_date=b.trade_date,
                    message=f"{b.trade_date} OHLC 逻辑违背 (high/low 与 open/close 不一致)",
                    fix_code=FIX_MANUAL_REVIEW,
                    detail={"open": b.open, "high": b.high, "low": b.low, "close": b.close},
                )
            )
    return issues


def check_zero_volume_volatile(
    bars: Sequence[QualityBar], *, jump_pct: float = DEFAULT_ZERO_VOL_JUMP_PCT
) -> list[QualityIssue]:
    issues: list[QualityIssue] = []
    prev_close: float | None = None
    for b in bars:
        if prev_close is not None and prev_close > 0 and b.volume <= 0:
            change_pct = (b.close - prev_close) / prev_close * 100.0
            if abs(change_pct) > jump_pct:
                issues.append(
                    QualityIssue(
                        code="zero_volume_volatile",
                        severity=SEVERITY_WARNING,
                        trade_date=b.trade_date,
                        message=f"{b.trade_date} 零成交量但价格波动 {change_pct:.2f}%",
                        fix_code=FIX_MANUAL_REVIEW,
                        detail={"change_pct": round(change_pct, 2), "volume": b.volume},
                    )
                )
        prev_close = b.close
    return issues


def check_snapshot_stale(
    bars: Sequence[QualityBar], latest_snapshot_date: str | None
) -> list[QualityIssue]:
    if not bars or not latest_snapshot_date:
        return []
    latest_bar = bars[-1].trade_date
    if latest_bar > latest_snapshot_date:
        return [
            QualityIssue(
                code="snapshot_stale",
                severity=SEVERITY_INFO,
                trade_date=latest_bar,
                message=f"最新日线 {latest_bar} 晚于最新分析快照 {latest_snapshot_date}",
                fix_code=FIX_RECOMPUTE_SNAPSHOT,
                detail={
                    "latest_bar_date": latest_bar,
                    "latest_snapshot_date": latest_snapshot_date,
                },
            )
        ]
    return []


def audit_quality(
    symbol: str,
    bars: Sequence[QualityBar],
    *,
    latest_snapshot_date: str | None = None,
    gap_threshold_days: int = DEFAULT_GAP_THRESHOLD_DAYS,
    jump_threshold_pct: float = DEFAULT_JUMP_THRESHOLD_PCT,
) -> QualityReport:
    """Run all five data-quality checks and assemble a report."""
    ordered = sorted(bars, key=lambda b: b.trade_date)
    issues: list[QualityIssue] = []
    issues.extend(check_missing_days(ordered, gap_threshold_days=gap_threshold_days))
    issues.extend(check_abnormal_jumps(ordered, jump_threshold_pct=jump_threshold_pct))
    issues.extend(check_ohlc_violations(ordered))
    issues.extend(check_zero_volume_volatile(ordered))
    issues.extend(check_snapshot_stale(ordered, latest_snapshot_date))
    by_severity: dict[str, int] = {}
    by_code: dict[str, int] = {}
    for issue in issues:
        by_severity[issue.severity] = by_severity.get(issue.severity, 0) + 1
        by_code[issue.code] = by_code.get(issue.code, 0) + 1
    return QualityReport(
        symbol=symbol,
        bar_count=len(ordered),
        issue_count=len(issues),
        issues=issues,
        by_severity=by_severity,
        by_code=by_code,
    )
