"""DB-free unit tests for read-only observation rule evaluation (Phase E)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from app.db.enums import AlertRuleType
from app.domain.alerts import AlertBarInput, AlertRuleInput, evaluate_rules

NOW = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)


def make_bar(
    idx: int,
    day: int,
    close: float,
    *,
    quality: str = "ok",
    conflict: bool = False,
    disclosed: datetime | None = None,
) -> AlertBarInput:
    bt = date(2026, 6, 1) + timedelta(days=day)
    return AlertBarInput(
        id=idx,
        security_id=1,
        business_time=bt,
        disclosed_at=disclosed
        or datetime.combine(bt, datetime.min.time(), tzinfo=UTC) + timedelta(hours=17),
        captured_at=NOW,
        close=close,
        source="mock",
        source_version="mock-v1",
        revision=idx,
        quality_status=quality,
        is_conflict=conflict,
    )


def rule(rid: int, rule_type: str, params: dict, **kw) -> AlertRuleInput:
    return AlertRuleInput(
        id=rid, name=f"规则{rid}", rule_type=rule_type, params=params, security_id=1, **kw
    )


def test_price_above_and_below():
    bars = {1: [make_bar(1, 0, 10), make_bar(2, 1, 12)]}
    res = evaluate_rules(
        [rule(1, AlertRuleType.PRICE_ABOVE.value, {"threshold": 11})], bars, now=NOW
    )
    assert len(res.triggered) == 1
    c = res.triggered[0]
    assert "12.00" in c.message
    assert len(c.evidence_refs) == 1
    assert c.evidence_refs[0].record_id == 2
    assert c.evidence_refs[0].disclosed_at is not None
    assert c.evidence_refs[0].quality_status == "ok"
    assert c.idempotency_key == "alert:1:2026-06-02:PRICE_ABOVE"

    res2 = evaluate_rules(
        [rule(2, AlertRuleType.PRICE_BELOW.value, {"threshold": 11})], bars, now=NOW
    )
    assert res2.triggered == []
    assert res2.skipped_no_hit == 1


def test_pct_change_above_uses_previous_disclosed_bar():
    bars = {1: [make_bar(1, 0, 10), make_bar(2, 1, 11.5)]}
    res = evaluate_rules(
        [rule(3, AlertRuleType.PCT_CHANGE_ABOVE.value, {"threshold_pct": 10.0})], bars, now=NOW
    )
    assert len(res.triggered) == 1
    assert "+15.00%" in res.triggered[0].message
    assert {r.record_id for r in res.triggered[0].evidence_refs} == {1, 2}


def test_quality_alert_binds_flagged_bars_and_global_scope():
    bars = {
        1: [make_bar(1, 0, 10), make_bar(2, 1, 11, quality="suspicious")],
        2: [make_bar(3, 0, 20, conflict=True)],
    }
    global_rule = AlertRuleInput(
        id=4, name="全局质量", rule_type=AlertRuleType.QUALITY_ALERT.value, enabled=True
    )
    res = evaluate_rules([global_rule], bars, now=NOW)
    assert len(res.triggered) == 1
    ref_ids = {r.record_id for r in res.triggered[0].evidence_refs}
    assert {2, 3} <= ref_ids
    assert all(
        r.quality_status in {"suspicious", "ok"} or r.field == "quality_status"
        for r in res.triggered[0].evidence_refs
    )


def test_point_in_time_guard_excludes_undisclosed_future_bars():
    future = NOW + timedelta(hours=1)
    bars = {
        1: [
            make_bar(1, 0, 10, disclosed=NOW - timedelta(days=1)),
            make_bar(2, 1, 99, disclosed=future),
        ]
    }
    res = evaluate_rules(
        [rule(5, AlertRuleType.PRICE_ABOVE.value, {"threshold": 50})], bars, now=NOW
    )
    assert res.triggered == []
    assert res.skipped_no_hit == 1


def test_cooldown_and_idempotency_dedupe():
    bars = {1: [make_bar(1, 0, 10), make_bar(2, 1, 12)]}
    r = rule(6, AlertRuleType.PRICE_ABOVE.value, {"threshold": 11}, cooldown_minutes=60)
    first = evaluate_rules([r], bars, now=NOW)
    assert len(first.triggered) == 1
    key = first.triggered[0].idempotency_key
    same_time = evaluate_rules([r], bars, now=NOW, existing_keys={key})
    assert same_time.triggered == [] and same_time.skipped_duplicate == 1
    within_cooldown = evaluate_rules(
        [r], bars, now=NOW + timedelta(minutes=30), recent_triggers={6: NOW}
    )
    assert within_cooldown.triggered == [] and within_cooldown.skipped_cooldown == 1
    after_cooldown = evaluate_rules(
        [r], bars, now=NOW + timedelta(minutes=61), recent_triggers={6: NOW}, existing_keys={key}
    )
    assert after_cooldown.triggered == [] and after_cooldown.skipped_duplicate == 1


def test_disabled_and_no_data_rules():
    r_disabled = rule(7, AlertRuleType.PRICE_ABOVE.value, {"threshold": 1}, enabled=False)
    r_empty = rule(8, AlertRuleType.PRICE_ABOVE.value, {"threshold": 1})
    res = evaluate_rules([r_disabled, r_empty], {}, now=NOW)
    assert res.skipped_disabled == 1
    assert res.skipped_no_data == 1
    assert res.triggered == []


def test_invalid_params_rejected():
    with pytest.raises(ValueError, match="threshold"):
        evaluate_rules(
            [rule(9, AlertRuleType.PRICE_ABOVE.value, {})], {1: [make_bar(1, 0, 10)]}, now=NOW
        )


def make_vol_bar(idx: int, day: int, close: float, volume: float) -> AlertBarInput:
    b = make_bar(idx, day, close)
    return AlertBarInput(
        id=b.id,
        security_id=b.security_id,
        business_time=b.business_time,
        disclosed_at=b.disclosed_at,
        captured_at=b.captured_at,
        close=b.close,
        source=b.source,
        source_version=b.source_version,
        revision=b.revision,
        quality_status="ok",
        volume=volume,
    )


def test_ma_cross_golden_and_death_cross():
    # Golden cross: closes [9, 8, 7, 10, 14] with fast=2 slow=4.
    bars = {
        1: [
            make_bar(1, 0, 9),
            make_bar(2, 1, 8),
            make_bar(3, 2, 7),
            make_bar(4, 3, 10),
            make_bar(5, 4, 14),
        ]
    }
    golden = evaluate_rules(
        [rule(20, AlertRuleType.MA_CROSS.value, {"fast_window": 2, "slow_window": 4})],
        bars,
        now=NOW,
    )
    assert len(golden.triggered) == 1
    assert "金叉" in golden.triggered[0].message
    assert golden.triggered[0].idempotency_key.endswith(":MA_CROSS")

    # Death cross: mirror image.
    down = {
        1: [
            make_bar(1, 0, 11),
            make_bar(2, 1, 12),
            make_bar(3, 2, 13),
            make_bar(4, 3, 10),
            make_bar(5, 4, 6),
        ]
    }
    death = evaluate_rules(
        [rule(21, AlertRuleType.MA_CROSS.value, {"fast_window": 2, "slow_window": 4})],
        down,
        now=NOW,
    )
    assert len(death.triggered) == 1
    assert "死叉" in death.triggered[0].message

    # No cross when no crossover happens.
    flat = {1: [make_bar(i, i, 10.0) for i in range(6)]}
    none = evaluate_rules(
        [rule(22, AlertRuleType.MA_CROSS.value, {"fast_window": 2, "slow_window": 4})],
        flat,
        now=NOW,
    )
    assert none.triggered == [] and none.skipped_no_hit == 1


def test_volume_spike_rule():
    bars = {
        1: [
            make_vol_bar(1, 0, 10, 100),
            make_vol_bar(2, 1, 10, 100),
            make_vol_bar(3, 2, 10, 100),
            make_vol_bar(4, 3, 10, 350),
        ]
    }
    hit = evaluate_rules(
        [rule(30, AlertRuleType.VOLUME_SPIKE.value, {"lookback": 3, "ratio": 2.0})],
        bars,
        now=NOW,
    )
    assert len(hit.triggered) == 1
    assert "量比 3.50x" in hit.triggered[0].message
    assert hit.triggered[0].evidence_refs[0].field == "volume"

    miss = evaluate_rules(
        [rule(31, AlertRuleType.VOLUME_SPIKE.value, {"lookback": 3, "ratio": 5.0})],
        bars,
        now=NOW,
    )
    assert miss.triggered == []


def test_new_rule_params_validation():
    from app.api.alerts_schemas import validate_rule_params

    assert validate_rule_params(AlertRuleType.MA_CROSS, {"fast_window": 5, "slow_window": 20}) == {
        "fast_window": 5,
        "slow_window": 20,
    }
    with pytest.raises(ValueError, match="fast_window must be smaller"):
        validate_rule_params(AlertRuleType.MA_CROSS, {"fast_window": 20, "slow_window": 5})
    with pytest.raises(ValueError, match="missing required param"):
        validate_rule_params(AlertRuleType.VOLUME_SPIKE, {"lookback": 5})
    with pytest.raises(ValueError, match="lookback must be <= 120"):
        validate_rule_params(AlertRuleType.VOLUME_SPIKE, {"lookback": 121, "ratio": 2})
