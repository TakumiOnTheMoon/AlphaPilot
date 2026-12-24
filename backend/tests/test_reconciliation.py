"""DB-free unit tests for Phase P portfolio reconciliation (accounting identity)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.domain.ledger import LedgerEvent, replay_transactions
from app.domain.reconciliation import (
    ReconciliationPosition,
    compute_reconciliation,
)

BASE = datetime(2026, 1, 10, 9, 30, tzinfo=UTC)


def pos(
    code: str,
    qty: float,
    cost: float,
    close: float | None,
) -> ReconciliationPosition:
    mv = qty * close if close is not None else None
    return ReconciliationPosition(
        security_id=1,
        code=code,
        name="测试",
        quantity=qty,
        avg_cost=cost / qty if qty else 0.0,
        total_cost=cost,
        latest_close=close,
        market_value=mv,
        unrealized_pnl=(mv - cost) if mv is not None else None,
    )


def test_identity_holds_for_full_ledger_flow():
    events = [
        LedgerEvent(
            id=1, tx_type="BUY", security_id=1, quantity=100, price=10, fee=5, business_time=BASE
        ),
        LedgerEvent(
            id=2,
            tx_type="SELL",
            security_id=1,
            quantity=50,
            price=12,
            fee=3,
            business_time=BASE.replace(day=20),
        ),
        LedgerEvent(
            id=3,
            tx_type="DIVIDEND",
            security_id=1,
            quantity=50,
            price=0.5,
            business_time=BASE.replace(day=25),
        ),
    ]
    state = replay_transactions(events)
    mv = 50 * 11.0
    report = compute_reconciliation(
        positions=[pos("600000", 50, state.total_cost, 11.0)],
        cash=state.cash_flow,
        realized_pnl=state.realized_pnl,
        dividends=state.dividends,
        fees=state.fees,
        total_cost=state.total_cost,
        invested_cost=state.invested_cost,
        transaction_count=state.transaction_count,
        active_transaction_count=state.active_transaction_count,
    )
    assert report.left_side == pytest.approx(report.right_side, abs=0.01)
    assert report.is_balanced is True
    assert report.difference == pytest.approx(0.0, abs=0.01)
    assert report.total_market_value == pytest.approx(mv)
    assert report.cash == pytest.approx(state.cash_flow)


def test_unbalanced_when_inconsistent_inputs():
    report = compute_reconciliation(
        positions=[pos("600000", 100, 1000, 12.0)],  # mv 1200, unreal 200
        cash=-1000,  # right = 200
        realized_pnl=0,
        dividends=0,
        fees=0,
        total_cost=1000,
    )
    assert report.is_balanced is True  # 200 == -1000 + 1200

    broken = compute_reconciliation(
        positions=[pos("600000", 100, 1000, 12.0)],
        cash=500,  # right = 1700 vs left 200
        realized_pnl=0,
        dividends=0,
        fees=0,
        total_cost=1000,
    )
    assert broken.is_balanced is False
    assert broken.difference == pytest.approx(200 - 1700)


def test_unvalued_position_is_valued_at_cost_and_flagged():
    p = ReconciliationPosition(
        security_id=1,
        code="600000",
        name="无价",
        quantity=100,
        avg_cost=10,
        total_cost=1000,
        latest_close=None,
        market_value=None,
        unrealized_pnl=None,
    )
    report = compute_reconciliation(
        positions=[p],
        cash=-1000,
        realized_pnl=0,
        dividends=0,
        fees=0,
        total_cost=1000,
    )
    assert report.unvalued_positions == ["600000 无价"]
    assert report.unrealized_pnl is None
    # valued at cost: left = 0 + 0 + (0) ... mv uses cost 1000 -> right = 0 -> balanced
    assert report.total_market_value == pytest.approx(1000.0)
    assert report.is_balanced is True


def test_reconciliation_route_registered_and_ai_notes_symbol_param():
    from app.main import app

    spec = app.openapi()
    assert "/api/v1/portfolio/reconciliation-report" in spec["paths"]
    notes_params = {p["name"] for p in spec["paths"]["/api/v1/ai/notes"]["get"]["parameters"]}
    assert "symbol" in notes_params
