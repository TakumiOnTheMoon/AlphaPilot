"""Phase E REST API: observation rules, in-app notifications and manual evaluation."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.alerts_schemas import (
    AlertEventListResponse,
    AlertEventOut,
    AlertRuleCreate,
    AlertRuleOut,
    AlertRuleUpdate,
    EvaluateRequest,
    EvaluateResponse,
    validate_rule_params,
)
from app.api.deps import CurrentUser, get_db, require_auth
from app.db.enums import AlertRuleType
from app.db.models import AlertEvent, AlertRule, SecurityMaster
from app.domain.evidence import EvidenceRef
from app.worker.alert_job import run_alert_evaluation

router = APIRouter(tags=["alerts"])


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _rule_out(rule: AlertRule) -> AlertRuleOut:
    return AlertRuleOut(
        id=rule.id,
        name=rule.name,
        security_id=rule.security_id,
        rule_type=rule.rule_type,
        params=rule.params or {},
        enabled=rule.enabled,
        cooldown_minutes=rule.cooldown_minutes,
        last_triggered_at=rule.last_triggered_at,
        created_at=rule.created_at,
    )


def _event_out(event: AlertEvent) -> AlertEventOut:
    return AlertEventOut(
        id=event.id,
        rule_id=event.rule_id,
        rule_name=event.rule_name,
        security_id=event.security_id,
        triggered_at=event.triggered_at,
        business_time=event.business_time,
        disclosed_at=event.disclosed_at,
        idempotency_key=event.idempotency_key,
        message=event.message,
        evidence_refs=[EvidenceRef.model_validate(r) for r in event.evidence_refs],
        channel=event.channel,
        is_read=event.is_read,
        read_at=event.read_at,
    )


@router.get("/alerts/rules", response_model=list[AlertRuleOut])
def list_rules(
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> list[AlertRuleOut]:
    rules = db.execute(select(AlertRule).order_by(AlertRule.id)).scalars().all()
    return [_rule_out(r) for r in rules]


@router.post("/alerts/rules", response_model=AlertRuleOut, status_code=201)
def create_rule(
    payload: AlertRuleCreate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> AlertRuleOut:
    if db.execute(select(AlertRule).where(AlertRule.name == payload.name)).scalars().first():
        raise _error(409, "duplicate_rule", f"规则名称已存在: {payload.name}")
    if payload.security_id is not None and db.get(SecurityMaster, payload.security_id) is None:
        raise _error(404, "not_found", f"security {payload.security_id} not found")
    rule = AlertRule(
        name=payload.name,
        security_id=payload.security_id,
        rule_type=payload.rule_type.value,
        params=payload.params,
        enabled=payload.enabled,
        cooldown_minutes=payload.cooldown_minutes,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return _rule_out(rule)


@router.patch("/alerts/rules/{rule_id}", response_model=AlertRuleOut)
def update_rule(
    rule_id: int,
    payload: AlertRuleUpdate,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> AlertRuleOut:
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise _error(404, "not_found", f"rule {rule_id} not found")
    if payload.name is not None and payload.name != rule.name:
        if db.execute(select(AlertRule).where(AlertRule.name == payload.name)).scalars().first():
            raise _error(409, "duplicate_rule", f"规则名称已存在: {payload.name}")
        rule.name = payload.name
    if payload.params is not None:
        try:
            rule.params = validate_rule_params(AlertRuleType(rule.rule_type), payload.params)
        except ValueError as exc:
            raise _error(422, "validation_error", str(exc)) from exc
    if payload.enabled is not None:
        rule.enabled = payload.enabled
    if payload.cooldown_minutes is not None:
        rule.cooldown_minutes = payload.cooldown_minutes
    db.commit()
    db.refresh(rule)
    return _rule_out(rule)


@router.delete("/alerts/rules/{rule_id}")
def delete_rule(
    rule_id: int,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> dict:
    """Delete rule configuration only; historical alert_events keep rule_name snapshot."""
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise _error(404, "not_found", f"rule {rule_id} not found")
    db.delete(rule)
    db.commit()
    return {"deleted": True, "id": rule_id}


@router.post("/alerts/evaluate", response_model=EvaluateResponse)
def evaluate_alerts(
    payload: EvaluateRequest,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> EvaluateResponse:
    """Run one observation scan via `run_job`; returns scan/trigger/skip counters."""
    summary = run_alert_evaluation(idempotency_key=payload.idempotency_key)
    return EvaluateResponse(
        job_status=summary.job_status,
        rows_processed=summary.rows_processed,
        rules_scanned=summary.rules_scanned,
        triggered=summary.triggered,
        skipped_disabled=summary.skipped_disabled,
        skipped_no_data=summary.skipped_no_data,
        skipped_cooldown=summary.skipped_cooldown,
        skipped_duplicate=summary.skipped_duplicate,
        skipped_no_hit=summary.skipped_no_hit,
    )


@router.get("/alerts/events", response_model=AlertEventListResponse)
def list_events(
    is_read: bool | None = Query(default=None),
    rule_id: int | None = Query(default=None),
    security_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> AlertEventListResponse:
    stmt = select(AlertEvent)
    if is_read is not None:
        stmt = stmt.where(AlertEvent.is_read.is_(is_read))
    if rule_id is not None:
        stmt = stmt.where(AlertEvent.rule_id == rule_id)
    if security_id is not None:
        stmt = stmt.where(AlertEvent.security_id == security_id)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0
    rows = (
        db.execute(stmt.order_by(AlertEvent.id.desc()).limit(limit).offset(offset)).scalars().all()
    )
    return AlertEventListResponse(
        items=[_event_out(e) for e in rows], total=total, limit=limit, offset=offset
    )


@router.post("/alerts/events/{event_id}/read", response_model=AlertEventOut)
def mark_event_read(
    event_id: int,
    db: Session = Depends(get_db),
    _auth: CurrentUser = Depends(require_auth),
) -> AlertEventOut:
    event = db.get(AlertEvent, event_id)
    if event is None:
        raise _error(404, "not_found", f"alert event {event_id} not found")
    if not event.is_read:
        event.is_read = True
        event.read_at = datetime.now(UTC)
        db.commit()
        db.refresh(event)
    return _event_out(event)
