"""Phase K/L schemas for data-source status, manual sync, backfill and audit log."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class SyncErrorOut(BaseModel):
    target: str
    error: str


class SyncRunOut(BaseModel):
    id: int
    provider: str
    trigger: str
    status: str
    started_at: datetime
    finished_at: datetime | None = None
    duration_ms: int | None = None
    targets_count: int = 0
    bars_written: int = 0
    errors: list[SyncErrorOut] = Field(default_factory=list)


class DataSourceResponse(BaseModel):
    provider: str
    is_mock: bool
    usage_boundary: str | None = None
    akshare_installed: bool
    provider_healthy: bool
    provider_message: str
    sync_enabled: bool
    scheduler_enabled: bool
    sync_cron: str
    request_interval_sec: float
    adjust: str
    lookback_days: int
    cooldown_sec: int
    last_sync: SyncRunOut | None = None


class SyncNowResponse(BaseModel):
    message: str
    sync: SyncRunOut


class BackfillRequest(BaseModel):
    """Controlled historical backfill (Phase L): bounded span, optional targets."""

    security_codes: list[str] | None = Field(default=None, max_length=50)
    start_date: date
    end_date: date


class SyncRunListResponse(BaseModel):
    items: list[SyncRunOut]
    total: int
    limit: int
    offset: int
