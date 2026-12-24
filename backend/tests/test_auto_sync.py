"""DB-free unit tests for Phase T auto-sync retry/schedule helpers."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.core.config import get_settings
from app.services.auto_sync import (
    AUTO_SYNC_JOB_ID,
    execute_with_retry,
    get_auto_sync_next_run_at,
    register_auto_sync_job,
)


class FakeScheduler:
    def __init__(self) -> None:
        self.jobs: list[dict] = []

    def add_job(self, func, **kwargs) -> None:  # noqa: ANN001
        self.jobs.append({"func": func, **kwargs})


def test_phase_t_config_defaults(monkeypatch):
    monkeypatch.delenv("AUTO_SYNC_ENABLED", raising=False)
    monkeypatch.delenv("REALTIME_QUOTES_MODE", raising=False)
    monkeypatch.delenv("QUOTES_INGEST_TOKEN", raising=False)
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.auto_sync_enabled is False
    assert settings.auto_sync_timezone == "Asia/Shanghai"
    assert settings.auto_sync_cron_hour == 15
    assert settings.auto_sync_cron_minute == 35
    assert settings.auto_sync_retry_max == 2
    assert settings.realtime_quotes_mode == "disabled"
    assert settings.realtime_poll_interval_seconds == 5
    assert settings.quotes_ingest_token == ""


def test_execute_with_retry_backoff_and_final_failure():
    calls = {"n": 0}
    sleeps: list[float] = []

    def flaky() -> dict[str, int]:
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError(f"boom-{calls['n']}")
        return {"ok": 1}

    result, attempts, error = execute_with_retry(
        flaky, max_retries=2, base_delay_seconds=0.1, sleep_fn=sleeps.append
    )
    assert result == {"ok": 1}
    assert attempts == 3
    assert error is None
    assert sleeps == [0.1, 0.2]

    sleeps.clear()

    def always_fail() -> dict[str, int]:
        raise ValueError("still broken")

    result, attempts, error = execute_with_retry(
        always_fail, max_retries=2, base_delay_seconds=0.1, sleep_fn=sleeps.append
    )
    assert result == {}
    assert attempts == 3
    assert error == "ValueError: still broken"
    assert sleeps == [0.1, 0.2]

    no_retry, attempts, error = execute_with_retry(
        always_fail, max_retries=0, sleep_fn=sleeps.append
    )
    assert no_retry == {} and attempts == 1 and error is not None


def test_register_auto_sync_job_is_gated_by_env(monkeypatch):
    monkeypatch.delenv("AUTO_SYNC_ENABLED", raising=False)
    get_settings.cache_clear()
    scheduler = FakeScheduler()
    assert register_auto_sync_job(scheduler) is False  # type: ignore[arg-type]
    assert scheduler.jobs == []

    monkeypatch.setenv("AUTO_SYNC_ENABLED", "true")
    monkeypatch.setenv("AUTO_SYNC_CRON_HOUR", "16")
    monkeypatch.setenv("AUTO_SYNC_CRON_MINUTE", "5")
    get_settings.cache_clear()
    assert register_auto_sync_job(scheduler) is True  # type: ignore[arg-type]
    assert len(scheduler.jobs) == 1
    job = scheduler.jobs[0]
    assert job["id"] == AUTO_SYNC_JOB_ID
    assert job["coalesce"] is True and job["max_instances"] == 1
    assert str(job["trigger"]) == "cron[day_of_week='mon-fri', hour='16', minute='5']"


def test_next_run_at_uses_configured_timezone(monkeypatch):
    monkeypatch.delenv("AUTO_SYNC_CRON_HOUR", raising=False)
    monkeypatch.delenv("AUTO_SYNC_CRON_MINUTE", raising=False)
    monkeypatch.delenv("AUTO_SYNC_TIMEZONE", raising=False)
    get_settings.cache_clear()
    # 2026-12-24 is Thursday; 15:35 Asia/Shanghai == 07:35 UTC.
    now = datetime(2026, 12, 24, 6, 0, tzinfo=UTC)
    nxt = get_auto_sync_next_run_at(now)
    assert nxt is not None
    assert nxt.astimezone(UTC) == datetime(2026, 12, 24, 7, 35, tzinfo=UTC)
    # After close on Friday, next run is Monday.
    fri_late = datetime(2026, 12, 25, 9, 0, tzinfo=UTC)
    nxt_monday = get_auto_sync_next_run_at(fri_late)
    assert nxt_monday is not None
    assert nxt_monday.astimezone(UTC) == datetime(2026, 12, 28, 7, 35, tzinfo=UTC)
    with pytest.raises(ValueError):
        # invalid env validation happens at settings parse time
        monkeypatch.setenv("AUTO_SYNC_CRON_HOUR", "99")
        get_settings.cache_clear()
        get_settings()
