"""Phase Y Stage 2: system diagnostics API (self-contained observability, no external stack).

Endpoints (all behind ``require_auth``):
- ``GET  /system/diagnostics/summary`` — DB latency, alembic revision, whitelisted table row
  counts, sync success rates, cooldown backend state and recent warning/error events.
- ``POST /system/diagnostics/cleanup`` — one-shot cleanup of expired cooldowns + old events.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.core.config import get_settings
from app.db.models import (
    AlertCooldown,
    SyncJobRun,
    SystemRuntimeEvent,
)

router = APIRouter(tags=["system"])

DIAGNOSTICS_NOTE = (
    "轻量自闭环运维诊断（数据全部来自本地 PostgreSQL）；"
    "仅用于运行排查研究辅助，不构成投资建议，不写账本。"
)

# Whitelist of tables whose row counts are safely reported (never arbitrary SQL).
WHITELIST_TABLES: tuple[str, ...] = (
    "symbol_analytics_snapshots",
    "alert_cooldowns",
    "sync_job_runs",
    "system_runtime_events",
    "backtest_runs",
    "auth_audit_logs",
)


class TableCountOut(BaseModel):
    table: str
    row_count: int


class SyncHealthOut(BaseModel):
    window: str
    total_runs: int = 0
    success_runs: int = 0
    success_rate_pct: float | None = None
    avg_duration_ms: float | None = None
    last_failure_message: str | None = None
    last_failure_at: datetime | None = None


class RuntimeEventOut(BaseModel):
    id: int
    event_type: str
    severity: str
    source: str
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class DiagnosticsSummaryResponse(BaseModel):
    app_version: str = "0.13.0"
    alembic_revision: str | None = None
    alembic_head: str | None = None
    db_latency_ms: float | None = None
    db_reachable: bool = True
    table_counts: list[TableCountOut] = Field(default_factory=list)
    sync_24h: SyncHealthOut
    sync_7d: SyncHealthOut
    cooldown_backend: str = "memory"
    active_cooldown_keys: int = 0
    recent_events: list[RuntimeEventOut] = Field(default_factory=list)
    recent_event_count: int = 0
    notice: str = DIAGNOSTICS_NOTE


class CleanupResponse(BaseModel):
    status: str = "success"
    expired_cooldowns_removed: int = 0
    old_events_removed: int = 0
    retention_days: int = 30
    reason: str | None = None
    notice: str = DIAGNOSTICS_NOTE


class DiagnosticJobOut(BaseModel):
    id: int
    job_name: str
    trigger_type: str
    status: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    records_added: int = 0
    records_updated: int = 0
    error_message: str | None = None


class DiagnosticJobsResponse(BaseModel):
    items: list[DiagnosticJobOut] = Field(default_factory=list)
    total: int = 0
    limit: int = 30
    offset: int = 0
    job_name: str | None = None
    status: str | None = None
    notice: str = DIAGNOSTICS_NOTE


class DiagnosticEventsResponse(BaseModel):
    items: list[RuntimeEventOut] = Field(default_factory=list)
    total: int = 0
    limit: int = 30
    offset: int = 0
    next_offset: int | None = None
    severity: str | None = None
    source: str | None = None
    event_type: str | None = None
    notice: str = DIAGNOSTICS_NOTE


MAX_DIAGNOSTICS_SPAN_DAYS = 90


def _alembic_revision(db: Session) -> str | None:
    try:
        rev = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
        return str(rev) if rev else None
    except Exception:  # noqa: BLE001 - alembic_version may not exist in alt schemas
        return None


def _sync_health(db: Session, *, hours: int, window: str, now: datetime) -> SyncHealthOut:
    since = now - timedelta(hours=hours)
    rows = (
        db.execute(
            select(SyncJobRun)
            .where(SyncJobRun.started_at >= since)
            .order_by(SyncJobRun.started_at.desc())
        )
        .scalars()
        .all()
    )
    if not rows:
        return SyncHealthOut(window=window)
    total = len(rows)
    success = sum(1 for r in rows if r.status == "success")
    durations = [float(r.duration_ms) for r in rows if r.duration_ms is not None]
    failures = [r for r in rows if r.status == "failed"]
    last_fail = failures[0] if failures else None
    return SyncHealthOut(
        window=window,
        total_runs=total,
        success_runs=success,
        success_rate_pct=round(success / total * 100, 2),
        avg_duration_ms=round(sum(durations) / len(durations), 2) if durations else None,
        last_failure_message=last_fail.error_message if last_fail else None,
        last_failure_at=last_fail.started_at if last_fail else None,
    )


@router.get("/system/diagnostics/summary", response_model=DiagnosticsSummaryResponse)
def diagnostics_summary(
    severity: str | None = Query(default=None, description="filter: info|warning|error|critical"),
    source: str | None = Query(default=None, description="filter: event source"),
    limit: int = Query(default=20, ge=1, le=200),
    force_refresh: bool = Query(default=False, description="bypass 30s table-count TTL cache"),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DiagnosticsSummaryResponse:
    """Aggregate self-contained runtime diagnostics (auth required)."""
    now = datetime.now(UTC)
    # DB round-trip latency.
    latency_ms: float | None = None
    db_reachable = True
    try:
        t0 = time.perf_counter()
        db.execute(text("SELECT 1")).scalar()
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    except Exception:  # noqa: BLE001
        db_reachable = False

    from app.services.diagnostics import get_cached_table_counts

    cached_counts = get_cached_table_counts(db, WHITELIST_TABLES, force_refresh=force_refresh)
    table_counts = [
        TableCountOut(table=name, row_count=cached_counts.get(name, 0)) for name in WHITELIST_TABLES
    ]

    event_stmt = select(SystemRuntimeEvent).order_by(SystemRuntimeEvent.id.desc())
    if severity:
        event_stmt = event_stmt.where(SystemRuntimeEvent.severity == severity.strip().lower())
    if source:
        event_stmt = event_stmt.where(SystemRuntimeEvent.source == source.strip())
    events = list(db.execute(event_stmt.limit(limit)).scalars().all())

    active_cooldowns = int(
        db.execute(
            select(func.count()).select_from(AlertCooldown).where(AlertCooldown.expires_at > now)
        ).scalar()
        or 0
    )

    revision = _alembic_revision(db)
    return DiagnosticsSummaryResponse(
        app_version=get_settings().app_version,
        alembic_revision=revision,
        alembic_head=revision,
        db_latency_ms=latency_ms,
        db_reachable=db_reachable,
        table_counts=table_counts,
        sync_24h=_sync_health(db, hours=24, window="24h", now=now),
        sync_7d=_sync_health(db, hours=24 * 7, window="7d", now=now),
        cooldown_backend=get_settings().alert_cooldown_backend,
        active_cooldown_keys=active_cooldowns,
        recent_events=[
            RuntimeEventOut(
                id=e.id,
                event_type=e.event_type,
                severity=e.severity,
                source=e.source,
                message=e.message,
                payload=e.payload or {},
                created_at=e.created_at,
            )
            for e in events
        ],
        recent_event_count=len(events),
        notice=DIAGNOSTICS_NOTE,
    )


@router.post("/system/diagnostics/cleanup", response_model=CleanupResponse)
def diagnostics_cleanup(
    retention_days: int = Query(default=30, ge=1, le=3650),
    dry_run: bool = Query(
        default=False, description="preview pending cleanup rows without deleting"
    ),
    force: bool = Query(default=False, description="bypass 1h maintenance throttle"),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> CleanupResponse:
    """Throttled cleanup of expired cooldowns + old runtime events (auth required)."""
    from app.services.diagnostics import reset_table_counts_cache, run_lightweight_maintenance

    outcome = run_lightweight_maintenance(
        db, retention_days=retention_days, dry_run=dry_run, force=force
    )
    if outcome["status"] == "success":
        reset_table_counts_cache()
    return CleanupResponse(
        status=outcome["status"],
        expired_cooldowns_removed=int(outcome.get("expired_cooldowns_removed", 0)),
        old_events_removed=int(outcome.get("old_events_removed", 0)),
        retention_days=retention_days,
        reason=outcome.get("reason"),
        notice=DIAGNOSTICS_NOTE,
    )


@router.get("/system/diagnostics/jobs", response_model=DiagnosticJobsResponse)
def diagnostics_jobs(
    job_name: str | None = Query(default=None, max_length=128),
    status: str | None = Query(
        default=None, pattern="^(succeeded|success|failed|running|skipped|partial)$"
    ),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100000),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DiagnosticJobsResponse:
    """Paginated sync_job_runs query with bounded time span and explicit columns."""
    since = datetime.now(UTC) - timedelta(days=MAX_DIAGNOSTICS_SPAN_DAYS)
    cols = (
        SyncJobRun.id,
        SyncJobRun.job_name,
        SyncJobRun.trigger_type,
        SyncJobRun.status,
        SyncJobRun.started_at,
        SyncJobRun.finished_at,
        SyncJobRun.duration_ms,
        SyncJobRun.records_added,
        SyncJobRun.records_updated,
        SyncJobRun.error_message,
    )
    stmt = select(*cols).where(SyncJobRun.started_at >= since)
    count_stmt = select(func.count()).select_from(SyncJobRun).where(SyncJobRun.started_at >= since)
    if job_name:
        stmt = stmt.where(SyncJobRun.job_name == job_name)
        count_stmt = count_stmt.where(SyncJobRun.job_name == job_name)
    if status:
        stmt = stmt.where(SyncJobRun.status == status)
        count_stmt = count_stmt.where(SyncJobRun.status == status)
    total = int(db.execute(count_stmt).scalar() or 0)
    rows = db.execute(stmt.order_by(SyncJobRun.id.desc()).limit(limit).offset(offset)).all()
    items = [
        DiagnosticJobOut(
            id=r[0],
            job_name=r[1],
            trigger_type=r[2],
            status=r[3],
            started_at=r[4],
            finished_at=r[5],
            duration_ms=r[6],
            records_added=r[7],
            records_updated=r[8],
            error_message=r[9],
        )
        for r in rows
    ]
    return DiagnosticJobsResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        job_name=job_name,
        status=status,
    )


@router.get("/system/diagnostics/events", response_model=DiagnosticEventsResponse)
def diagnostics_events(
    severity: str | None = Query(default=None, pattern="^(info|warning|error|critical)$"),
    source: str | None = Query(default=None, max_length=64),
    event_type: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100000),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> DiagnosticEventsResponse:
    """Paginated system_runtime_events query with bounded span and explicit columns."""
    since = datetime.now(UTC) - timedelta(days=MAX_DIAGNOSTICS_SPAN_DAYS)
    cols = (
        SystemRuntimeEvent.id,
        SystemRuntimeEvent.event_type,
        SystemRuntimeEvent.severity,
        SystemRuntimeEvent.source,
        SystemRuntimeEvent.message,
        SystemRuntimeEvent.payload,
        SystemRuntimeEvent.created_at,
    )
    stmt = select(*cols).where(SystemRuntimeEvent.created_at >= since)
    count_stmt = (
        select(func.count())
        .select_from(SystemRuntimeEvent)
        .where(SystemRuntimeEvent.created_at >= since)
    )
    if severity:
        stmt = stmt.where(SystemRuntimeEvent.severity == severity)
        count_stmt = count_stmt.where(SystemRuntimeEvent.severity == severity)
    if source:
        stmt = stmt.where(SystemRuntimeEvent.source == source)
        count_stmt = count_stmt.where(SystemRuntimeEvent.source == source)
    if event_type:
        stmt = stmt.where(SystemRuntimeEvent.event_type == event_type)
        count_stmt = count_stmt.where(SystemRuntimeEvent.event_type == event_type)
    total = int(db.execute(count_stmt).scalar() or 0)
    rows = db.execute(stmt.order_by(SystemRuntimeEvent.id.desc()).limit(limit).offset(offset)).all()
    items = [
        RuntimeEventOut(
            id=r[0],
            event_type=r[1],
            severity=r[2],
            source=r[3],
            message=r[4],
            payload=r[5] or {},
            created_at=r[6],
        )
        for r in rows
    ]
    return DiagnosticEventsResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        next_offset=offset + limit if offset + limit < total else None,
        severity=severity,
        source=source,
        event_type=event_type,
    )


# ---- A04: strictly whitelisted, redacted runtime config self-check ----


class SafeRuntimeConfigOut(BaseModel):
    app_version: str
    auth_required: bool
    auto_sync_enabled: bool
    auto_sync_quality_audit_enabled: bool
    watchlist_digest_telegram_enabled: bool
    realtime_quotes_mode: str
    alert_cooldown_backend: str
    request_log_slow_ms: int
    rate_limit_enabled: bool
    notify_feishu_enabled: bool
    notify_dingtalk_enabled: bool
    notify_wecom_enabled: bool
    notify_discord_enabled: bool
    notify_slack_enabled: bool
    notify_webhook_enabled: bool
    alert_rules_auto_dispatch_enabled: bool


@router.get("/system/diagnostics/config", response_model=SafeRuntimeConfigOut)
def diagnostics_config(
    _auth: CurrentUser = Depends(require_auth),
) -> SafeRuntimeConfigOut:
    """Return only non-sensitive, explicitly whitelisted runtime switches (no secrets/DSN)."""
    settings = get_settings()
    return SafeRuntimeConfigOut(
        app_version=settings.app_version,
        auth_required=settings.auth_required,
        auto_sync_enabled=settings.auto_sync_enabled,
        auto_sync_quality_audit_enabled=settings.auto_sync_quality_audit_enabled,
        watchlist_digest_telegram_enabled=settings.watchlist_digest_telegram_enabled,
        realtime_quotes_mode=settings.realtime_quotes_mode,
        alert_cooldown_backend=settings.alert_cooldown_backend,
        request_log_slow_ms=settings.request_log_slow_ms,
        rate_limit_enabled=settings.rate_limit_enabled,
        notify_feishu_enabled=settings.notify_feishu_enabled,
        notify_dingtalk_enabled=settings.notify_dingtalk_enabled,
        notify_wecom_enabled=settings.notify_wecom_enabled,
        notify_discord_enabled=settings.notify_discord_enabled,
        notify_slack_enabled=settings.notify_slack_enabled,
        notify_webhook_enabled=settings.notify_webhook_enabled,
        alert_rules_auto_dispatch_enabled=settings.alert_rules_auto_dispatch_enabled,
    )
