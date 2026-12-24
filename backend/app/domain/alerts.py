"""Pure-function observation rule evaluator (Phase E; read-only alerts only, no trading).

Uses `is_point_in_time_available` (ADR-0004) to prevent look-ahead bias; every triggered
candidate carries an `EvidenceRef` bound to the concrete `market_bars` row(s). Rules are
interpreted from a strict whitelist of types/params — no eval, no arbitrary code execution.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.db.enums import AlertRuleType
from app.domain.evidence import EvidenceRef
from app.domain.quality import is_point_in_time_available

DEFAULT_QUALITY_STATUSES = frozenset({"suspicious", "conflict", "partial", "missing", "stale"})


@dataclass(frozen=True)
class AlertRuleInput:
    id: int
    name: str
    rule_type: str
    params: dict[str, Any] = field(default_factory=dict)
    security_id: int | None = None
    enabled: bool = True
    cooldown_minutes: int = 60
    last_triggered_at: datetime | None = None


@dataclass(frozen=True)
class AlertBarInput:
    id: int
    security_id: int
    business_time: date
    disclosed_at: datetime | None
    captured_at: datetime | None
    close: float
    source: str
    source_version: str | None = None
    revision: int = 0
    quality_status: str = "ok"
    is_conflict: bool = False
    volume: float = 0.0


@dataclass(frozen=True)
class AlertCandidate:
    rule_id: int
    rule_name: str
    security_id: int | None
    business_time: date
    disclosed_at: datetime | None
    idempotency_key: str
    message: str
    evidence_refs: list[EvidenceRef]
    channel: str = "in_app"


@dataclass
class EvaluationResult:
    scanned_rules: int = 0
    triggered: list[AlertCandidate] = field(default_factory=list)
    skipped_disabled: int = 0
    skipped_no_data: int = 0
    skipped_cooldown: int = 0
    skipped_duplicate: int = 0
    skipped_no_hit: int = 0


def ref_from_bar(bar: AlertBarInput, field_name: str = "close") -> EvidenceRef:
    return EvidenceRef(
        table="market_bars",
        record_id=bar.id,
        source=bar.source,
        source_version=bar.source_version,
        revision=bar.revision,
        business_time=bar.business_time,
        disclosed_at=bar.disclosed_at,
        captured_at=bar.captured_at,
        quality_status=bar.quality_status,
        field=field_name,
    )


def _available_bars(
    bars: Iterable[AlertBarInput], now: datetime, *, trusted_only: bool
) -> list[AlertBarInput]:
    out = [
        b
        for b in bars
        if is_point_in_time_available(b.disclosed_at, b.business_time, now)
        and b.disclosed_at is not None
        and b.disclosed_at <= now
    ]
    if trusted_only:
        out = [b for b in out if b.quality_status == "ok" and not b.is_conflict]
    return sorted(out, key=lambda b: (b.business_time, b.id))


def _threshold(params: dict[str, Any], key: str = "threshold") -> float:
    value = params.get(key)
    if value is None:
        raise ValueError(f"规则缺少参数 {key}")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"规则参数 {key} 不是有效数字") from exc


def _ma(values: Sequence[float], window: int) -> float | None:
    if window <= 0 or len(values) < window:
        return None
    return sum(values[-window:]) / window


def _evaluate_ma_cross(rule: AlertRuleInput, bars: list[AlertBarInput]) -> AlertCandidate | None:
    """Golden/death cross on the latest disclosed bar: fast MA crosses slow MA."""
    fast = int(rule.params.get("fast_window", 0))
    slow = int(rule.params.get("slow_window", 0))
    if fast <= 0 or slow <= fast:
        raise ValueError("MA_CROSS 需要 0 < fast_window < slow_window")
    if len(bars) < slow + 1:
        return None
    closes = [b.close for b in bars]
    fast_now = _ma(closes, fast)
    slow_now = _ma(closes, slow)
    fast_prev = _ma(closes[:-1], fast)
    slow_prev = _ma(closes[:-1], slow)
    if None in (fast_now, slow_now, fast_prev, slow_prev):
        return None
    assert fast_now is not None and slow_now is not None
    assert fast_prev is not None and slow_prev is not None
    latest = bars[-1]
    if fast_prev <= slow_prev and fast_now > slow_now:
        kind = "金叉(上穿)"
    elif fast_prev >= slow_prev and fast_now < slow_now:
        kind = "死叉(下穿)"
    else:
        return None
    return AlertCandidate(
        rule_id=rule.id,
        rule_name=rule.name,
        security_id=latest.security_id,
        business_time=latest.business_time,
        disclosed_at=latest.disclosed_at,
        idempotency_key=f"alert:{rule.id}:{latest.business_time.isoformat()}:MA_CROSS",
        message=(
            f"均线{kind}：MA{fast} {fast_now:.2f} vs MA{slow} {slow_now:.2f}"
            f"（{latest.business_time}，{latest.source}）"
        ),
        evidence_refs=[ref_from_bar(latest, "close")],
    )


def _evaluate_volume_spike(
    rule: AlertRuleInput, bars: list[AlertBarInput]
) -> AlertCandidate | None:
    """Latest volume >= ratio * average volume of the previous `lookback` bars."""
    lookback = int(rule.params.get("lookback", 0))
    ratio = float(rule.params.get("ratio", 0))
    if lookback < 1 or ratio <= 0:
        raise ValueError("VOLUME_SPIKE 需要 lookback>=1 且 ratio>0")
    if len(bars) < lookback + 1:
        return None
    latest = bars[-1]
    if latest.volume <= 0:
        return None
    window = [b.volume for b in bars[-lookback - 1 : -1] if b.volume > 0]
    if not window:
        return None
    avg = sum(window) / len(window)
    if avg <= 0:
        return None
    multiple = latest.volume / avg
    if multiple < ratio:
        return None
    return AlertCandidate(
        rule_id=rule.id,
        rule_name=rule.name,
        security_id=latest.security_id,
        business_time=latest.business_time,
        disclosed_at=latest.disclosed_at,
        idempotency_key=f"alert:{rule.id}:{latest.business_time.isoformat()}:VOLUME_SPIKE",
        message=(
            f"成交量放大：量比 {multiple:.2f}x ≥ 阈值 {ratio:.2f}x"
            f"（前{lookback}日均量 {avg:.0f}，当日 {latest.volume:.0f}，{latest.source}）"
        ),
        evidence_refs=[ref_from_bar(latest, "volume")],
    )


def evaluate_rules(
    rules: Sequence[AlertRuleInput],
    bars_by_security: dict[int, list[AlertBarInput]],
    *,
    now: datetime,
    existing_keys: set[str] | None = None,
    recent_triggers: dict[int, datetime] | None = None,
    on_notification: Callable[[AlertCandidate], str] | None = None,
) -> EvaluationResult:
    """Evaluate whitelisted rules against disclosed bars; return candidates with evidence."""
    result = EvaluationResult(scanned_rules=len(rules))
    seen_keys = existing_keys or set()
    recent = recent_triggers or {}

    for rule in sorted(rules, key=lambda r: r.id):
        if not rule.enabled:
            result.skipped_disabled += 1
            continue
        if rule.rule_type not in {t.value for t in AlertRuleType}:
            result.skipped_no_data += 1
            continue

        raw_bars = (
            list(bars_by_security.get(rule.security_id, []))
            if rule.security_id is not None
            else [b for group in bars_by_security.values() for b in group]
        )
        trusted_only = rule.rule_type != AlertRuleType.QUALITY_ALERT.value
        bars = _available_bars(raw_bars, now, trusted_only=trusted_only)
        if not bars:
            result.skipped_no_data += 1
            continue

        last_triggered = recent.get(rule.id) or rule.last_triggered_at
        if (
            last_triggered is not None
            and (now - last_triggered).total_seconds() < rule.cooldown_minutes * 60
        ):
            result.skipped_cooldown += 1
            continue

        candidate: AlertCandidate | None = None
        latest = bars[-1]
        if rule.rule_type == AlertRuleType.PRICE_ABOVE.value:
            threshold = _threshold(rule.params)
            if latest.close > threshold:
                candidate = AlertCandidate(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    security_id=latest.security_id,
                    business_time=latest.business_time,
                    disclosed_at=latest.disclosed_at,
                    idempotency_key=f"alert:{rule.id}:{latest.business_time.isoformat()}:PRICE_ABOVE",
                    message=f"价格上破：收盘 {latest.close:.2f} > 阈值 {threshold:.2f}（{latest.business_time}，{latest.source}）",
                    evidence_refs=[ref_from_bar(latest, "close")],
                )
        elif rule.rule_type == AlertRuleType.PRICE_BELOW.value:
            threshold = _threshold(rule.params)
            if latest.close < threshold:
                candidate = AlertCandidate(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    security_id=latest.security_id,
                    business_time=latest.business_time,
                    disclosed_at=latest.disclosed_at,
                    idempotency_key=f"alert:{rule.id}:{latest.business_time.isoformat()}:PRICE_BELOW",
                    message=f"价格下破：收盘 {latest.close:.2f} < 阈值 {threshold:.2f}（{latest.business_time}，{latest.source}）",
                    evidence_refs=[ref_from_bar(latest, "close")],
                )
        elif rule.rule_type == AlertRuleType.PCT_CHANGE_ABOVE.value:
            threshold = _threshold(rule.params, "threshold_pct")
            if len(bars) >= 2 and bars[-2].close > 0:
                prev = bars[-2]
                change_pct = (latest.close - prev.close) / prev.close * 100
                if change_pct >= threshold:
                    candidate = AlertCandidate(
                        rule_id=rule.id,
                        rule_name=rule.name,
                        security_id=latest.security_id,
                        business_time=latest.business_time,
                        disclosed_at=latest.disclosed_at,
                        idempotency_key=f"alert:{rule.id}:{latest.business_time.isoformat()}:PCT_CHANGE_ABOVE",
                        message=(
                            f"日涨跌幅达到 {change_pct:+.2f}% ≥ 阈值 {threshold:.2f}%"
                            f"（{prev.business_time}→{latest.business_time}，{latest.source}）"
                        ),
                        evidence_refs=[ref_from_bar(prev, "close"), ref_from_bar(latest, "close")],
                    )
        elif rule.rule_type == AlertRuleType.MA_CROSS.value:
            candidate = _evaluate_ma_cross(rule, bars)
        elif rule.rule_type == AlertRuleType.VOLUME_SPIKE.value:
            candidate = _evaluate_volume_spike(rule, bars)
        elif rule.rule_type == AlertRuleType.QUALITY_ALERT.value:
            statuses = set(rule.params.get("statuses") or DEFAULT_QUALITY_STATUSES)
            flagged = [b for b in bars if b.quality_status in statuses or b.is_conflict]
            if flagged:
                top = flagged[-5:]
                summary = ", ".join(sorted({f"{b.quality_status}#{b.id}" for b in top}))
                candidate = AlertCandidate(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    security_id=top[-1].security_id,
                    business_time=top[-1].business_time,
                    disclosed_at=top[-1].disclosed_at,
                    idempotency_key=f"alert:{rule.id}:{top[-1].business_time.isoformat()}:QUALITY_ALERT",
                    message=f"数据质量告警：{len(flagged)} 条记录异常/冲突（{summary}），请核验后使用。",
                    evidence_refs=[ref_from_bar(b, "quality_status") for b in top],
                )

        if candidate is None:
            result.skipped_no_hit += 1
            continue
        if candidate.idempotency_key in seen_keys:
            result.skipped_duplicate += 1
            continue
        seen_keys.add(candidate.idempotency_key)
        if on_notification is not None:
            on_notification(candidate)
        result.triggered.append(candidate)

    return result
