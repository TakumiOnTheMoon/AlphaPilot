"""Phase V Stage 3: DB-free local data health assessment tests."""

from __future__ import annotations

from datetime import date

from app.domain.data_health import DataHealthInput, assess_data_health


def test_assess_data_health_healthy_with_coverage_and_sync():
    expected = [date(2026, 1, day) for day in range(5, 15)]
    result = assess_data_health(
        DataHealthInput(
            stock_count=15,
            bar_count=1500,
            earliest_trade_date=date(2025, 1, 2),
            latest_trade_date=expected[-1],
            expected_trading_days=expected,
            covered_trading_days=expected,
            sync_statuses_7d=["success", "success", "success", "skipped"],
            alert_hits_7d=2,
            quality_ok_pct=99.1,
        )
    )
    assert result.status == "healthy"
    assert result.missing_trading_days == 0 and result.missing_dates == []
    assert result.sync_success_rate_7d == 100.0
    assert result.sync_success_count_7d == 3 and result.sync_skipped_count_7d == 1
    assert result.alert_hits_7d == 2
    assert result.reasons == []
    assert "不构成投资建议" in result.note


def test_assess_data_health_attention_on_missing_or_low_success():
    expected = [date(2026, 1, day) for day in range(5, 15)]
    result = assess_data_health(
        DataHealthInput(
            stock_count=15,
            bar_count=1200,
            earliest_trade_date=date(2025, 1, 2),
            latest_trade_date=expected[-1],
            expected_trading_days=expected,
            covered_trading_days=expected[:-2],
            sync_statuses_7d=["success", "failed", "failed"],
            alert_hits_7d=3,
            quality_ok_pct=92.0,
        )
    )
    assert result.status == "attention"
    assert result.missing_trading_days == 2
    assert result.missing_dates == expected[-2:]
    assert result.sync_success_rate_7d == 33.33
    assert result.sync_failed_count_7d == 2
    assert len(result.reasons) == 3


def test_assess_data_health_empty_db_and_no_sync_runs():
    empty = assess_data_health(DataHealthInput())
    assert empty.status == "attention"
    assert empty.sync_success_rate_7d is None
    assert empty.stock_count == 0 and empty.bar_count == 0
    assert len(empty.reasons) == 2
