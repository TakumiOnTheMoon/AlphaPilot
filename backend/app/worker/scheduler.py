"""APScheduler single-instance scheduler boundary (ADR-0007).

No Celery/Redis. One active scheduler per process; guarded by a lock row
(`JobRun` with idempotency key `scheduler:leader`) to avoid concurrent
schedulers across instances.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.enums import JobStatus
from app.db.models import JobRun
from app.db.session import session_scope
from app.services.auto_sync import register_auto_sync_job
from app.worker.alert_job import register_alert_job
from app.worker.ingestion import run_mock_ingestion
from app.worker.market_sync import register_akshare_sync_job

logger = get_logger(__name__)

LEADER_KEY = "scheduler:leader"


class SchedulerBoundary:
    def __init__(self) -> None:
        self._scheduler: BackgroundScheduler | None = None
        self._leader_run_id: int | None = None

    def _acquire_leader(self) -> bool:
        """Acquire/reclaim the singleton leader row; refuse another live scheduler."""
        now = datetime.now(UTC)
        try:
            with session_scope() as session:
                existing = session.execute(
                    select(JobRun).where(JobRun.idempotency_key == LEADER_KEY)
                ).scalar_one_or_none()
                if existing is not None:
                    updated = existing.updated_at
                    if updated is not None and updated.tzinfo is None:
                        updated = updated.replace(tzinfo=UTC)
                    if (
                        existing.status == JobStatus.RUNNING.value
                        and updated is not None
                        and now - updated < timedelta(minutes=5)
                    ):
                        logger.warning(
                            "scheduler leader lock already held; refusing to start a second scheduler"
                        )
                        return False
                    # Previous process shut down cleanly or crashed >5 min ago: reclaim.
                    existing.status = JobStatus.RUNNING.value
                    existing.started_at = now
                    existing.finished_at = None
                    existing.error = None
                    session.flush()
                    self._leader_run_id = existing.id
                    return True
                run = JobRun(
                    job_name="scheduler-leader",
                    idempotency_key=LEADER_KEY,
                    status=JobStatus.RUNNING.value,
                    started_at=now,
                )
                session.add(run)
                session.flush()
                self._leader_run_id = run.id
            return True
        except IntegrityError:
            logger.warning(
                "scheduler leader lock already held; refusing to start a second scheduler"
            )
            return False

    def start(self, interval_seconds: int = 3600) -> bool:
        if not self._acquire_leader():
            return False
        self._scheduler = BackgroundScheduler(
            timezone="Asia/Shanghai", job_defaults={"coalesce": True, "max_instances": 1}
        )
        self._scheduler.add_job(
            _scheduled_ingestion,
            trigger=IntervalTrigger(seconds=interval_seconds),
            id="mock_ingestion",
            replace_existing=True,
        )
        register_alert_job(self._scheduler)
        register_akshare_sync_job(self._scheduler)
        register_auto_sync_job(self._scheduler)
        self._scheduler.start()
        logger.info(
            "scheduler started (single instance; auto_sync_enabled=%s)",
            get_settings().auto_sync_enabled,
        )
        return True

    def shutdown(self) -> None:
        if self._scheduler is not None:
            self._scheduler.shutdown(wait=False)
            self._scheduler = None
        if self._leader_run_id is not None:
            with session_scope() as session:
                run = session.get(JobRun, self._leader_run_id)
                if run is not None:
                    run.status = JobStatus.SUCCESS.value
                    run.finished_at = datetime.now(UTC)
            self._leader_run_id = None
        logger.info("scheduler stopped")


def _scheduled_ingestion() -> None:
    run_mock_ingestion(idempotency_key="ingestion:mock:scheduled")


def run_once() -> bool:
    """Entrypoint to run a single scheduled ingestion (used by tests/CLI)."""
    configure_logging()
    result = run_mock_ingestion(idempotency_key="ingestion:mock:manual")
    return result.status == "success"
