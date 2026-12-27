"""A16: pure-Python sentinel alert rules engine."""

from __future__ import annotations

import pytest

from app.domain.alert_rules_engine import (
    AlertRuleConfig,
    check_confluence_surge,
    check_drawdown_breach,
    check_portfolio_drift,
    check_regime_shift,
    evaluate_alert_rules,
    format_alert_digest,
)


def test_four_rule_families_and_severities():
    # 1. portfolio drift (threshold 0.05): A is 0.7 vs target 0.5 -> 0.2 drift (critical), B 0.3 -> warning
    drift = check_portfolio_drift(
        [{"symbol": "A", "shares": 70}, {"symbol": "B", "shares": 30}],
        0.0,
        {"A": 0.5, "B": 0.5},
        {"A": 10.0, "B": 10.0},
        drift_threshold=0.05,
    )
    assert {t.rule_id for t in drift} == {"portfolio_drift"}
    assert drift[0].severity == "critical"
    assert drift[1].severity == "critical"
    warning = check_portfolio_drift(
        [{"symbol": "A", "shares": 58}, {"symbol": "B", "shares": 42}],
        0.0,
        {"A": 0.5, "B": 0.5},
        {"A": 10.0, "B": 10.0},
        drift_threshold=0.05,
    )
    assert warning[0].severity == "warning"
    assert drift[0].cooldown_key == "sentinel:portfolio_drift:A"
    assert (
        drift[0].cooldown_key
        == check_portfolio_drift(
            [{"symbol": "A", "shares": 70}, {"symbol": "B", "shares": 30}],
            0.0,
            {"A": 0.5, "B": 0.5},
            {"A": 10.0, "B": 10.0},
            drift_threshold=0.05,
        )[0].cooldown_key
    )
    assert check_portfolio_drift({"A": 50}, 0, {"A": 0.5}, {"A": 10}, drift_threshold=0.05) == []

    # 2. regime shift
    panic = check_regime_shift("bull_low_vol", "bear_high_vol")
    assert len(panic) == 1 and panic[0].severity == "critical"
    assert panic[0].cooldown_key == "sentinel:regime_shift:bear_high_vol"
    assert check_regime_shift("bull_low_vol", "bear_low_vol")[0].severity == "warning"
    assert check_regime_shift("bull_low_vol", "bull_low_vol") == []
    assert check_regime_shift(None, "bear_high_vol") == []

    # 3. confluence surge
    surge = check_confluence_surge(5, 2, min_confluence=4, surge_delta=2)
    assert len(surge) == 1 and surge[0].severity == "critical"
    assert check_confluence_surge(4, 4, min_confluence=4, surge_delta=2) == []
    assert check_confluence_surge(3, 0, min_confluence=4, surge_delta=2) == []
    assert check_confluence_surge(4, None, min_confluence=4, surge_delta=2)[0].severity == "warning"

    # 4. drawdown / volatility breach
    dd = check_drawdown_breach(0.18, 0.25, drawdown_threshold=0.15, volatility_threshold=0.20)
    assert len(dd) == 2
    assert dd[0].severity == "warning" and dd[1].severity == "warning"
    assert check_drawdown_breach(0.32, drawdown_threshold=0.15)[0].severity == "critical"
    assert check_drawdown_breach(0.05, drawdown_threshold=0.15) == []

    triggers = evaluate_alert_rules(
        AlertRuleConfig(),
        current_positions={"A": 70, "B": 30},
        cash_balance=0,
        target_weights={"A": 0.5, "B": 0.5},
        prices={"A": 10, "B": 10},
        prev_regime="bull_low_vol",
        current_regime="bear_high_vol",
        confluence_count=5,
        prev_confluence_count=2,
        drawdown=0.18,
    )
    assert len(triggers) == 5
    digest = format_alert_digest(triggers, as_of="2026-12-27")
    assert "哨兵预警摘要" in digest and "portfolio_drift" in digest and "不构成投资建议" in digest
    assert "无规则命中" in format_alert_digest([])

    with pytest.raises(ValueError):
        check_portfolio_drift({}, 0, {}, {}, drift_threshold=0)
    with pytest.raises(ValueError):
        check_drawdown_breach(0.1, drawdown_threshold=0)
