"""Phase Y Stage 4 DB-free tests: data-quality audit (5 classes + no false positives)."""

from __future__ import annotations

from datetime import date

from app.domain.data_quality import (
    FIX_MANUAL_REVIEW,
    FIX_RECOMPUTE_SNAPSHOT,
    FIX_RESYNC_RANGE,
    SEVERITY_CRITICAL,
    SEVERITY_INFO,
    SEVERITY_WARNING,
    QualityBar,
    audit_quality,
)


def _day(i: int) -> str:
    return date.fromordinal(date(2026, 1, 1).toordinal() + i).isoformat()


def _clean_bars(n: int = 10) -> list[QualityBar]:
    out: list[QualityBar] = []
    for i in range(n):
        close = 10.0 + i * 0.2
        out.append(
            QualityBar(
                trade_date=_day(i),
                open=close - 0.05,
                high=close + 0.5,
                low=close - 0.5,
                close=close,
                volume=1000,
            )
        )
    return out


def test_clean_series_has_zero_issues():
    bars = _clean_bars(15)
    report = audit_quality("1", bars, latest_snapshot_date=bars[-1].trade_date)
    assert report.issue_count == 0
    assert report.by_severity == {}
    assert report.by_code == {}
    assert report.bar_count == 15


def test_missing_trading_days():
    bars = [
        QualityBar(trade_date=_day(0), open=10, high=10.5, low=9.5, close=10, volume=100),
        QualityBar(trade_date=_day(1), open=10, high=10.5, low=9.5, close=10, volume=100),
        # Jump 20 days into the future -> big gap.
        QualityBar(trade_date=_day(21), open=10, high=10.5, low=9.5, close=10, volume=100),
    ]
    report = audit_quality("1", bars)
    codes = report.by_code
    assert codes.get("missing_trading_days", 0) >= 1
    issue = next(i for i in report.issues if i.code == "missing_trading_days")
    assert issue.severity == SEVERITY_WARNING
    assert issue.fix_code == FIX_RESYNC_RANGE
    assert issue.detail["gap_days"] == 20


def test_abnormal_jump():
    bars = [
        QualityBar(trade_date=_day(0), open=10, high=10.5, low=9.5, close=10, volume=100),
        QualityBar(trade_date=_day(1), open=10, high=12.5, low=9.5, close=12.5, volume=100),
    ]
    report = audit_quality("1", bars)
    assert report.by_code.get("abnormal_jump", 0) == 1
    issue = next(i for i in report.issues if i.code == "abnormal_jump")
    assert issue.severity == SEVERITY_WARNING
    assert issue.fix_code == FIX_MANUAL_REVIEW


def test_ohlc_violation_and_non_positive_price():
    bars = [
        # high < max(open, close) -> violation
        QualityBar(trade_date=_day(0), open=10, high=10.2, low=9.5, close=11, volume=100),
        # zero/negative price -> violation
        QualityBar(trade_date=_day(1), open=0, high=0.5, low=0, close=0.5, volume=100),
    ]
    report = audit_quality("1", bars)
    ohlc_issues = [i for i in report.issues if i.code == "ohlc_violation"]
    assert len(ohlc_issues) == 2
    assert all(i.severity == SEVERITY_CRITICAL for i in ohlc_issues)
    assert all(i.fix_code == FIX_MANUAL_REVIEW for i in ohlc_issues)


def test_zero_volume_volatile():
    bars = [
        QualityBar(trade_date=_day(0), open=10, high=10.5, low=9.5, close=10, volume=100),
        # zero volume but close moves +5% -> zero_volume_volatile
        QualityBar(trade_date=_day(1), open=10.5, high=10.6, low=10.4, close=10.5, volume=0),
    ]
    report = audit_quality("1", bars)
    assert report.by_code.get("zero_volume_volatile", 0) == 1
    issue = next(i for i in report.issues if i.code == "zero_volume_volatile")
    assert issue.severity == SEVERITY_WARNING
    assert issue.fix_code == FIX_MANUAL_REVIEW


def test_snapshot_stale():
    bars = _clean_bars(5)
    # Snapshot older than the latest bar -> stale.
    report = audit_quality("1", bars, latest_snapshot_date=bars[0].trade_date)
    assert report.by_code.get("snapshot_stale", 0) == 1
    issue = next(i for i in report.issues if i.code == "snapshot_stale")
    assert issue.severity == SEVERITY_INFO
    assert issue.fix_code == FIX_RECOMPUTE_SNAPSHOT


def test_all_five_issue_classes_detected_together():
    bars = [
        QualityBar(trade_date=_day(0), open=10, high=10.5, low=9.5, close=10, volume=100),
        # zero-volume volatile (volume 0, +5%)
        QualityBar(trade_date=_day(1), open=10.5, high=10.6, low=10.4, close=10.5, volume=0),
        # ohlc violation + abnormal jump (high < close, +18%)
        QualityBar(trade_date=_day(2), open=11.0, high=11.1, low=10.9, close=12.4, volume=100),
        # big gap (day 30) -> missing_trading_days
        QualityBar(trade_date=_day(30), open=12.4, high=12.6, low=12.2, close=12.4, volume=100),
    ]
    report = audit_quality("1", bars, latest_snapshot_date=_day(0))
    for code in (
        "missing_trading_days",
        "abnormal_jump",
        "ohlc_violation",
        "zero_volume_volatile",
        "snapshot_stale",
    ):
        assert report.by_code.get(code, 0) >= 1, f"expected {code} to be detected"
