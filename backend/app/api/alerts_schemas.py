"""Pydantic v2 schemas for Phase E observation rules and in-app alerts."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.db.enums import AlertRuleType
from app.domain.evidence import EvidenceRef

ALLOWED_RULE_PARAMS: dict[str, set[str]] = {
    AlertRuleType.PRICE_ABOVE.value: {"threshold"},
    AlertRuleType.PRICE_BELOW.value: {"threshold"},
    AlertRuleType.PCT_CHANGE_ABOVE.value: {"threshold_pct"},
    AlertRuleType.QUALITY_ALERT.value: {"statuses"},
    AlertRuleType.MA_CROSS.value: {"fast_window", "slow_window"},
    AlertRuleType.VOLUME_SPIKE.value: {"lookback", "ratio"},
}


def _positive_number(params: dict[str, Any], key: str) -> float:
    if key not in params:
        raise ValueError(f"missing required param: {key}")
    value = params[key]
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{key} must be a positive number")
    return float(value)


def _positive_int(params: dict[str, Any], key: str, minimum: int = 1) -> int:
    if key not in params:
        raise ValueError(f"missing required param: {key}")
    value = params[key]
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"{key} must be an integer >= {minimum}")
    return value


def validate_rule_params(rule_type: AlertRuleType, params: dict[str, Any]) -> dict[str, Any]:
    allowed = ALLOWED_RULE_PARAMS[rule_type.value]
    unknown = set(params) - allowed
    if unknown:
        raise ValueError(f"unsupported params for {rule_type.value}: {', '.join(sorted(unknown))}")
    if rule_type in {
        AlertRuleType.PRICE_ABOVE,
        AlertRuleType.PRICE_BELOW,
        AlertRuleType.PCT_CHANGE_ABOVE,
    }:
        key = "threshold_pct" if rule_type == AlertRuleType.PCT_CHANGE_ABOVE else "threshold"
        _positive_number(params, key)
    elif rule_type == AlertRuleType.MA_CROSS:
        fast = _positive_int(params, "fast_window", 1)
        slow = _positive_int(params, "slow_window", 2)
        if fast >= slow:
            raise ValueError("fast_window must be smaller than slow_window")
        if slow > 250:
            raise ValueError("slow_window must be <= 250")
    elif rule_type == AlertRuleType.VOLUME_SPIKE:
        lookback = _positive_int(params, "lookback", 2)
        if lookback > 120:
            raise ValueError("lookback must be <= 120")
        _positive_number(params, "ratio")
    elif rule_type == AlertRuleType.QUALITY_ALERT and "statuses" in params:
        statuses = params["statuses"]
        if not isinstance(statuses, list) or not all(isinstance(s, str) for s in statuses):
            raise ValueError("statuses must be a list of strings")
        params = {**params, "statuses": statuses[:10]}
    return params


class AlertRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    security_id: int | None = Field(default=None, ge=1)
    rule_type: AlertRuleType
    params: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    cooldown_minutes: int = Field(default=60, ge=0, le=10080)

    @model_validator(mode="after")
    def _check(self) -> AlertRuleCreate:
        self.params = validate_rule_params(self.rule_type, self.params)
        if self.rule_type != AlertRuleType.QUALITY_ALERT and self.security_id is None:
            raise ValueError("security_id is required for price/pct-change/ma/volume rules")
        return self


class AlertRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    params: dict[str, Any] | None = None
    enabled: bool | None = None
    cooldown_minutes: int | None = Field(default=None, ge=0, le=10080)


class AlertRuleOut(BaseModel):
    id: int
    name: str
    security_id: int | None = None
    rule_type: str
    params: dict[str, Any]
    enabled: bool
    cooldown_minutes: int
    last_triggered_at: datetime | None = None
    created_at: datetime


class AlertEventOut(BaseModel):
    id: int
    rule_id: int | None = None
    rule_name: str
    security_id: int | None = None
    triggered_at: datetime
    business_time: date | None = None
    disclosed_at: datetime | None = None
    idempotency_key: str
    message: str
    evidence_refs: list[EvidenceRef]
    channel: str
    is_read: bool
    read_at: datetime | None = None


class AlertEventListResponse(BaseModel):
    items: list[AlertEventOut]
    total: int
    limit: int
    offset: int


class EvaluateRequest(BaseModel):
    idempotency_key: str | None = Field(default=None, max_length=256)


class EvaluateResponse(BaseModel):
    job_status: str
    rows_processed: int
    rules_scanned: int
    triggered: int
    skipped_disabled: int
    skipped_no_data: int
    skipped_cooldown: int
    skipped_duplicate: int
    skipped_no_hit: int
