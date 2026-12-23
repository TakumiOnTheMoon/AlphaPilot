"""APScheduler single-instance scheduler boundary (ADR-0007).

No Celery/Redis. One active scheduler per process; guarded by a lock row
(`JobRun` with idempotency key `scheduler:leader`) to avoid concurrent
schedulers across instances.
"""

from __future__ import annotations

from datetime import UTC, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.exc import IntegrityError

from app.core.logging import configure_logging, get_logger
from app.db.enums import JobStatus
from app.db.models import JobRun
from app.db.session import session_scope
from app.worker.alert_job import register_alert_job
from app.worker.ingestion import run_mock_ingestion

logger = get_logger(__name__)

LEADER_KEY = "scheduler:leader"


class SchedulerBoundary:
    def __init__(self) -> None:
        self._scheduler: BackgroundScheduler | None = None
        self._leader_run_id: int | None = None

    def _acquire_leader(self) -> bool:
        try:
            with session_scope() as session:
                run = JobRun(
                    job_name="scheduler-leader",
                    idempotency_key=LEADER_KEY,
                    status=JobStatus.RUNNING.value,
                    started_at=datetime.now(UTC),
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
        self._scheduler.start()
        logger.info("scheduler started (single instance)")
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
