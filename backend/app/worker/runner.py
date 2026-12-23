"""Job execution governance: idempotency, lock, timeout, retry, status (ADR-0007)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError

from app.core.logging import get_logger
from app.db.enums import JobStatus
from app.db.models import JobRun
from app.db.session import session_scope

logger = get_logger(__name__)


@dataclass
class JobResult:
    status: str
    rows_processed: int = 0
    error: str | None = None


def _utcnow() -> datetime:
    return datetime.now(UTC)


def run_job(
    job_name: str,
    idempotency_key: str,
    operation: Callable[[int], int],
    *,
    timeout_seconds: float = 30.0,
    max_attempts: int = 3,
) -> JobResult:
    """Run a job with idempotency locking, timeout, retry and status persistence.

    Idempotency: a `JobRun` row with a unique `idempotency_key` acts as the lock.
    A concurrent duplicate insert fails with IntegrityError -> SKIPPED.
    """
    run_id: int | None = None
    try:
        with session_scope() as session:
            run = JobRun(
                job_name=job_name,
                idempotency_key=idempotency_key,
                status=JobStatus.PENDING.value,
                started_at=_utcnow(),
            )
            session.add(run)
            session.flush()
            run_id = run.id
    except IntegrityError:
        logger.info("job %s skipped (duplicate idempotency key %s)", job_name, idempotency_key)
        return JobResult(status=JobStatus.SKIPPED.value, error="duplicate idempotency key")

    attempts = 0
    last_error: str | None = None
    while attempts < max_attempts:
        attempts += 1
        _mark(run_id, status=JobStatus.RUNNING.value, attempt=attempts)
        started = time.monotonic()
        try:
            rows = operation(run_id)
        except TimeoutError as exc:
            last_error = f"timeout: {exc}"
            _mark(run_id, status=JobStatus.TIMEOUT.value, error=last_error)
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            _mark(run_id, status=JobStatus.FAILED.value, error=last_error)
        else:
            if time.monotonic() - started > timeout_seconds:
                last_error = "exceeded timeout_seconds"
                _mark(run_id, status=JobStatus.TIMEOUT.value, error=last_error)
            else:
                _mark(run_id, status=JobStatus.SUCCESS.value, rows=rows, error=None)
                return JobResult(status=JobStatus.SUCCESS.value, rows_processed=rows)
        if attempts >= max_attempts:
            break
        time.sleep(min(2.0, 0.2 * attempts))

    final_status = JobStatus.FAILED.value
    return JobResult(status=final_status, error=last_error)


def _mark(
    run_id: int | None,
    *,
    status: str,
    attempt: int | None = None,
    rows: int | None = None,
    error: str | None = None,
) -> None:
    if run_id is None:
        return
    with session_scope() as session:
        run = session.get(JobRun, run_id)
        if run is None:
            return
        run.status = status
        if attempt is not None:
            run.attempt = attempt
        if rows is not None:
            run.rows_processed = rows
        if error is not None:
            run.error = error
        if status in {
            JobStatus.SUCCESS.value,
            JobStatus.FAILED.value,
            JobStatus.TIMEOUT.value,
        }:
            run.finished_at = _utcnow()
