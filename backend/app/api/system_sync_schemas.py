"""Phase K schemas for data-source status and manual sync."""

from __future__ import annotations

from datetime import datetime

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
