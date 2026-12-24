"""Phase K/L schemas for data-source status, manual sync, backfill and audit log."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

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


# ---- Phase T: auto sync pipeline observation ----


class AutoSyncRunOut(BaseModel):
    id: int
    job_name: str
    trigger_type: str
    status: str
    started_at: datetime
    finished_at: datetime | None = None
    duration_ms: int | None = None
    records_added: int = 0
    records_updated: int = 0
    error_message: str | None = None
    details_json: dict[str, Any] = Field(default_factory=dict)


class AutoSyncStatusResponse(BaseModel):
    enabled: bool
    timezone: str
    cron: str
    retry_max: int
    next_run_at: datetime | None = None
    scheduler_enabled: bool = False
    realtime_quotes_mode: str = "disabled"
    last_status: str | None = None
    total: int = 0
    history: list[AutoSyncRunOut] = Field(default_factory=list)


class AutoSyncTriggerResponse(BaseModel):
    message: str
    status: str
    run: AutoSyncRunOut | None = None


# ---- Phase U Stage 2: Telegram notifications ----


class NotificationStatusResponse(BaseModel):
    enabled: bool
    state: str
    telegram_configured: bool
    token_configured: bool
    chat_id_configured: bool
    alert_cooldown_minutes: int
    channel: str = "telegram"


class NotificationTestResponse(BaseModel):
    sent: bool
    message: str
