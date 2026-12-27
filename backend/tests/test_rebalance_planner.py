"""A12: pure-Python rebalance trade planner core."""

from __future__ import annotations

import pytest

from app.domain.rebalance_planner import build_rebalance_plan


def test_rebalance_plan_drift_lot_and_cash_safety():
    positions = [{"symbol": "A", "shares": 100}, {"symbol": "B", "shares": 100}]
    plan = build_rebalance_plan(
        positions,
        cash_balance=10000,
        target_weights={"A": 0.3, "B": 0.7},
        prices={"A": 100.0, "B": 100.0},
        drift_threshold=0.02,
        min_trade_amount=100.0,
        lot_size=10,
        fee_bps=10,
        slippage_bps=5,
    )
    by_sym = {o["symbol"]: o for o in plan["orders"]}
    assert by_sym["A"]["side"] == "SELL"
    assert by_sym["B"]["side"] == "BUY"
    assert by_sym["A"]["trade_shares"] % 10 == 0
    assert by_sym["B"]["trade_shares"] % 10 == 0
    assert plan["summary"]["projected_cash"] >= 0
    assert plan["summary"]["total_estimated_cost"] > 0
    assert plan["summary"]["order_count"] == 2

    # Threshold filters tiny drift to HOLD.
    hold = build_rebalance_plan(
        positions,
        cash_balance=0,
        target_weights={"A": 0.5, "B": 0.5},
        prices={"A": 100.0, "B": 100.0},
        drift_threshold=0.02,
    )
    assert all(o["side"] == "HOLD" for o in hold["orders"])

    # Insufficient cash caps BUY and keeps projected cash non-negative.
    cashless = build_rebalance_plan(
        [],
        cash_balance=500,
        target_weights={"A": 0.5, "B": 0.5},
        prices={"A": 100.0, "B": 100.0},
        drift_threshold=0.02,
        lot_size=10,
    )
    assert cashless["summary"]["projected_cash"] >= 0
    assert cashless["summary"]["total_buy_amount"] <= 500

    with pytest.raises(ValueError):
        build_rebalance_plan([], 0, {"A": 1}, {"A": 100})
    with pytest.raises(ValueError):
        build_rebalance_plan([], 100, {"A": 1}, {"A": 100}, lot_size=0)
