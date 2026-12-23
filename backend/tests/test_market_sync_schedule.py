"""Offline unit tests for Phase K sync registration gate and target parsing."""

from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import get_settings
from app.worker.market_sync import SYNC_JOB_ID, parse_index_targets, register_akshare_sync_job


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
