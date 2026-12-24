"""Offline unit tests for Phase K sync registration gate and target parsing."""

from __future__ import annotations

from datetime import date

import pytest
from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import get_settings
from app.worker import market_sync
from app.worker.market_sync import (
    MAX_BACKFILL_SPAN_DAYS,
    SYNC_JOB_ID,
    parse_index_targets,
    register_akshare_sync_job,
    validate_backfill_range,
)


def test_parse_index_targets():
    assert parse_index_targets(
        "000001.SH, 000300.sh ,399006.SZ, 000001.SH, invalid, 600000.SH"
    ) == [
        ("000001", "SH"),
        ("000300", "SH"),
        ("399006", "SZ"),
        ("600000", "SH"),
    ]


def test_register_akshare_sync_job_gate(monkeypatch):
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    monkeypatch.setenv("AKSHARE_SYNC_CRON", "30 16 * * 1-5")

    monkeypatch.setenv("MARKET_DATA_PROVIDER", "mock")
    monkeypatch.setenv("AKSHARE_SYNC_ENABLED", "true")
    get_settings.cache_clear()
    assert register_akshare_sync_job(scheduler) is False
    assert scheduler.get_job(SYNC_JOB_ID) is None

    monkeypatch.setenv("MARKET_DATA_PROVIDER", "akshare")
    monkeypatch.setenv("AKSHARE_SYNC_ENABLED", "false")
    get_settings.cache_clear()
    assert register_akshare_sync_job(scheduler) is False
    assert scheduler.get_job(SYNC_JOB_ID) is None

    monkeypatch.setenv("AKSHARE_SYNC_ENABLED", "true")
    get_settings.cache_clear()
    assert register_akshare_sync_job(scheduler) is True
    job = scheduler.get_job(SYNC_JOB_ID)
    assert job is not None
    trigger = job.trigger
    fields = {f.name: str(f) for f in trigger.fields}
    assert fields["hour"] == "16"
    assert fields["minute"] == "30"
    assert fields["day_of_week"] == "1-5"
    assert "Asia/Shanghai" in str(trigger.timezone)


def test_validate_backfill_range_bounds():
    today = date(2026, 12, 24)
    validate_backfill_range(date(2025, 12, 24), today, today=today)  # exactly 365 days
    with pytest.raises(ValueError, match="不能超过"):
        validate_backfill_range(date(today.year - 2, 1, 1), today, today=today)  # > 365 days
    with pytest.raises(ValueError, match="不能晚于"):
        validate_backfill_range(date(2026, 12, 1), date(2026, 11, 1), today=today)
    with pytest.raises(ValueError, match="不能晚于今天"):
        validate_backfill_range(date(2026, 12, 1), date(2026, 12, 25), today=today)
    assert MAX_BACKFILL_SPAN_DAYS == 365


def test_sync_single_flight_lock_skips_when_busy(monkeypatch):
    class BusyLock:
        def acquire(self, blocking: bool = True) -> bool:
            assert blocking is False
            return False

    monkeypatch.setattr(market_sync, "_SYNC_EXECUTION_LOCK", BusyLock())
    outcome = market_sync.run_akshare_market_sync(trigger="manual")
    assert outcome.status == "skipped"
    assert outcome.job_status == "skipped"
