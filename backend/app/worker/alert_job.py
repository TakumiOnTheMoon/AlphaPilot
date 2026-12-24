"""Phase E: scheduled/manual alert evaluation job (APScheduler + run_job governance).

Read-only observation: scans market bars, appends `alert_events` and `job_runs` rows,
and dispatches local notification adapters. Never trades or mutates ledger facts.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import func, select

from app.core.logging import configure_logging, get_logger
from app.db.models import AlertEvent, AlertRule, MarketBar
from app.db.session import session_scope
from app.domain.alerts import AlertBarInput, AlertRuleInput, evaluate_rules
from app.providers.notification import dispatch_notification
from app.worker.runner import run_job

logger = get_logger(__name__)


@dataclass
class AlertEvaluationSummary:
    job_status: str
    rows_processed: int = 0
    rules_scanned: int = 0
    triggered: int = 0
    skipped_disabled: int = 0
    skipped_no_data: int = 0
    skipped_cooldown: int = 0
    skipped_duplicate: int = 0
    skipped_no_hit: int = 0


def run_alert_evaluation(
    *,
    idempotency_key: str | None = None,
    now: datetime | None = None,
) -> AlertEvaluationSummary:
    """Run one rule scan through `run_job` (idempotency/lock/status in `job_runs`)."""
    eval_now = now or datetime.now(UTC)
    key = idempotency_key or f"alert-eval:{uuid4().hex}"
    counters: dict[str, int] = {}

    def _operation(_run_id: int) -> int:
        with session_scope() as session:
            rules = list(session.execute(select(AlertRule).order_by(AlertRule.id)).scalars().all())
            bars = list(
                session.execute(
                    select(MarketBar)
                    .where(MarketBar.adjust_type == "none", MarketBar.disclosed_at.is_not(None))
                    .order_by(MarketBar.trade_date, MarketBar.id)
                )
                .scalars()
                .all()
            )
            existing_keys = set(session.execute(select(AlertEvent.idempotency_key)).scalars().all())
            recent: dict[int, datetime] = {}
            for rid, max_ts in session.execute(
                select(AlertEvent.rule_id, func.max(AlertEvent.triggered_at))
                .where(AlertEvent.rule_id.is_not(None))
                .group_by(AlertEvent.rule_id)
            ):
                if rid is not None and max_ts is not None:
                    recent[int(rid)] = max_ts

            rule_inputs = [
                AlertRuleInput(
                    id=r.id,
                    name=r.name,
                    rule_type=r.rule_type,
                    params=r.params or {},
                    security_id=r.security_id,
                    enabled=r.enabled,
                    cooldown_minutes=r.cooldown_minutes,
                    last_triggered_at=r.last_triggered_at,
                )
                for r in rules
            ]
            bars_by_security: dict[int, list[AlertBarInput]] = defaultdict(list)
            for b in bars:
                bars_by_security[int(b.security_id)].append(
                    AlertBarInput(
                        id=b.id,
                        security_id=int(b.security_id),
                        business_time=b.business_time,
                        disclosed_at=b.disclosed_at,
                        captured_at=b.captured_at,
                        close=b.close,
                        volume=b.volume,
                        source=b.source,
                        source_version=b.source_version,
                        revision=b.revision,
                        quality_status=b.quality_status,
                        is_conflict=b.is_conflict,
                    )
                )

            result = evaluate_rules(
                rule_inputs,
                bars_by_security,
                now=eval_now,
                existing_keys=existing_keys,
                recent_triggers=recent,
                on_notification=dispatch_notification,
            )
            rules_by_id = {r.id: r for r in rules}
            for candidate in result.triggered:
                session.add(
                    AlertEvent(
                        rule_id=candidate.rule_id,
                        rule_name=candidate.rule_name,
                        security_id=candidate.security_id,
                        triggered_at=eval_now,
                        business_time=candidate.business_time,
                        disclosed_at=candidate.disclosed_at,
                        idempotency_key=candidate.idempotency_key,
                        message=candidate.message,
                        evidence_refs=[r.model_dump(mode="json") for r in candidate.evidence_refs],
                        channel=candidate.channel,
                        is_read=False,
                    )
                )
                rule = rules_by_id.get(candidate.rule_id)
                if rule is not None:
                    rule.last_triggered_at = eval_now
            counters.update(
                rules_scanned=result.scanned_rules,
                triggered=len(result.triggered),
                skipped_disabled=result.skipped_disabled,
                skipped_no_data=result.skipped_no_data,
                skipped_cooldown=result.skipped_cooldown,
                skipped_duplicate=result.skipped_duplicate,
                skipped_no_hit=result.skipped_no_hit,
            )
            return len(result.triggered)

    job = run_job("alert_evaluation", key, _operation, timeout_seconds=60.0, max_attempts=1)
    return AlertEvaluationSummary(
        job_status=job.status, rows_processed=job.rows_processed, **counters
    )


def register_alert_job(scheduler: BackgroundScheduler, interval_minutes: int = 15) -> None:
    """Attach observation rule evaluation to the existing single APScheduler."""
    scheduler.add_job(
        _scheduled_alert_evaluation,
        trigger=IntervalTrigger(minutes=interval_minutes),
        id="alert_evaluation",
        replace_existing=True,
    )


def _scheduled_alert_evaluation() -> None:
    summary = run_alert_evaluation(
        idempotency_key=f"alert-eval:scheduled:{datetime.now(UTC).date().isoformat()}"
    )
    logger.info("scheduled alert evaluation: %s", summary)


def main() -> None:
    configure_logging()
    print(run_alert_evaluation())


if __name__ == "__main__":
    main()
