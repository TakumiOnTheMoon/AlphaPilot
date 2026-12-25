"""Phase X Stage 4: batch analytics snapshot refresh with advisory lock + job tracking.

Reuses ``sync_job_runs`` for audit and a dedicated PostgreSQL advisory lock to prevent
concurrent re-entry. Per-symbol failures are captured into ``errors[]`` so one bad symbol
never aborts the batch. ``dry_run`` returns the pending target list + lock state without
writing snapshots. Never writes the ledger or places orders.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.models import SecurityMaster, SyncJobRun, WatchlistItem
from app.db.session import get_engine, session_scope

logger = get_logger(__name__)

SNAPSHOT_BATCH_JOB_NAME = "analytics_snapshot_batch"
SNAPSHOT_BATCH_LOCK_KEY = 728391045188  # distinct 64-bit advisory lock key


@dataclass
class SnapshotBatchOutcome:
    status: str  # success | partial | failed | skipped | dry_run
    dry_run: bool = False
    lock_acquired: bool = True
    requested: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)
    results: list[dict[str, Any]] = field(default_factory=list)
    targets: list[int] = field(default_factory=list)
    run_id: int | None = None
    duration_ms: int = 0
    details: dict[str, Any] = field(default_factory=dict)


def resolve_batch_targets(
    db: Session,
    *,
    symbols: list[int] | None = None,
    tag: str | None = None,
) -> list[int]:
    """Resolve target security_ids: explicit list > watchlist tag filter > all watchlist items."""
    if symbols:
        seen: set[int] = set()
        out: list[int] = []
        for sid in symbols:
            if sid not in seen:
                seen.add(sid)
                out.append(int(sid))
        return out
    items = db.execute(select(WatchlistItem).order_by(WatchlistItem.id)).scalars().all()
    if tag:
        norm = tag.strip().lstrip("#")
        items = [
            item
            for item in items
            if norm in [str(t) for t in (item.tags_json or [])]
            or norm.lower() in [str(t).lower() for t in (item.tags_json or [])]
        ]
    seen2: set[int] = set()
    out2: list[int] = []
    for item in items:
        sid = int(item.security_id)
        if sid not in seen2:
            seen2.add(sid)
            out2.append(sid)
    return out2


def _security_exists(db: Session, security_id: int) -> bool:
    return db.get(SecurityMaster, security_id) is not None


def run_snapshot_batch(
    *,
    symbols: list[int] | None = None,
    tag: str | None = None,
    benchmark_symbol: str | None = None,
    dry_run: bool = False,
) -> SnapshotBatchOutcome:
    """Batch compute+upsert analytics snapshots for many symbols (advisory-lock guarded)."""
    started = datetime.now(UTC)
    with session_scope() as db:
        targets = resolve_batch_targets(db, symbols=symbols, tag=tag)

    if dry_run:
        with get_engine().connect() as lock_conn:
            acquired = bool(
                lock_conn.execute(
                    text("SELECT pg_try_advisory_lock(:key)"), {"key": SNAPSHOT_BATCH_LOCK_KEY}
                ).scalar()
            )
            lock_conn.commit()
            if acquired:
                lock_conn.execute(
                    text("SELECT pg_advisory_unlock(:key)"), {"key": SNAPSHOT_BATCH_LOCK_KEY}
                )
                lock_conn.commit()
        return SnapshotBatchOutcome(
            status="dry_run",
            dry_run=True,
            lock_acquired=acquired,
            requested=len(targets),
            skipped=len(targets),
            targets=targets,
            details={"lock_available": acquired},
        )

    with get_engine().connect() as lock_conn:
        acquired = bool(
            lock_conn.execute(
                text("SELECT pg_try_advisory_lock(:key)"), {"key": SNAPSHOT_BATCH_LOCK_KEY}
            ).scalar()
        )
        lock_conn.commit()
        if not acquired:
            with session_scope() as skip_session:
                skipped = SyncJobRun(
                    job_name=SNAPSHOT_BATCH_JOB_NAME,
                    trigger_type="manual",
                    status="skipped",
                    started_at=started,
                    finished_at=datetime.now(UTC),
                    details_json={"reason": "advisory_lock_held"},
                )
                skip_session.add(skipped)
                skip_session.flush()
                return SnapshotBatchOutcome(
                    status="skipped",
                    lock_acquired=False,
                    requested=len(targets),
                    skipped=len(targets),
                    targets=targets,
                    run_id=skipped.id,
                    details={"reason": "advisory_lock_held"},
                )
        try:
            return _run_batch_locked(
                targets=targets,
                benchmark_symbol=benchmark_symbol,
                started=started,
            )
        finally:
            try:
                lock_conn.execute(
                    text("SELECT pg_advisory_unlock(:key)"), {"key": SNAPSHOT_BATCH_LOCK_KEY}
                )
                lock_conn.commit()
            except Exception:  # noqa: BLE001 - best effort unlock
                pass


def _run_batch_locked(
    *,
    targets: list[int],
    benchmark_symbol: str | None,
    started: datetime,
) -> SnapshotBatchOutcome:
    from app.api.research import (
        _compute_and_upsert_snapshot,
        _resolve_benchmark_security_id,
    )

    with session_scope() as session:
        run = SyncJobRun(
            job_name=SNAPSHOT_BATCH_JOB_NAME,
            trigger_type="manual",
            status="running",
            started_at=started,
            details_json={},
        )
        session.add(run)
        session.flush()
        run_id_holder = run.id
        session.commit()
        benchmark_id = _resolve_benchmark_security_id(session, benchmark_symbol)
        succeeded = 0
        failed = 0
        errors: list[dict[str, Any]] = []
        results: list[dict[str, Any]] = []
        for sid in targets:
            try:
                if not _security_exists(session, sid):
                    failed += 1
                    errors.append({"symbol": sid, "error": "not_found"})
                    continue
                snap = _compute_and_upsert_snapshot(
                    session,
                    sid,
                    benchmark_security_id=benchmark_id,
                    benchmark_symbol=benchmark_symbol.strip() if benchmark_symbol else None,
                )
                succeeded += 1
                results.append(
                    {
                        "symbol": sid,
                        "as_of_date": snap.as_of_date.isoformat(),
                        "benchmark_symbol": snap.benchmark_symbol,
                    }
                )
            except Exception as exc:  # noqa: BLE001 - per-symbol fault tolerance
                session.rollback()
                failed += 1
                errors.append({"symbol": sid, "error": f"{type(exc).__name__}: {exc}"})
                logger.warning("snapshot batch symbol %s failed: %s", sid, exc)
        finished = datetime.now(UTC)
        duration_ms = max(0, int((finished - started).total_seconds() * 1000))
        session.commit()
    # Re-fetch the run row in a fresh session to set final status (robust to per-symbol
    # rollbacks that may have detached the original ORM instance).
    status = "failed"
    with session_scope() as final_session:
        run_row = final_session.get(SyncJobRun, run_id_holder)
        if run_row is not None:
            run_row.finished_at = finished
            run_row.duration_ms = duration_ms
            run_row.records_added = succeeded
            if failed == 0:
                run_row.status = "success"
            elif succeeded == 0:
                run_row.status = "failed"
            else:
                run_row.status = "partial"
            run_row.details_json = {
                "requested": len(targets),
                "succeeded": succeeded,
                "failed": failed,
                "errors": errors,
                "benchmark_symbol": benchmark_symbol,
            }
            status = run_row.status
            final_session.flush()
    return SnapshotBatchOutcome(
        status=status,
        dry_run=False,
        lock_acquired=True,
        requested=len(targets),
        succeeded=succeeded,
        failed=failed,
        errors=errors,
        results=results,
        targets=targets,
        run_id=run_id_holder,
        duration_ms=duration_ms,
        details={"benchmark_symbol": benchmark_symbol},
    )


def latest_batch_run(db: Session) -> SyncJobRun | None:
    """Most recent snapshot batch job run (for the summary endpoint)."""
    return (
        db.execute(
            select(SyncJobRun)
            .where(SyncJobRun.job_name == SNAPSHOT_BATCH_JOB_NAME)
            .order_by(SyncJobRun.id.desc())
            .limit(1)
        )
        .scalars()
        .first()
    )
