"""DB-free unit tests for the pure-function portfolio ledger replay engine (Phase C)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.db.enums import TransactionType
from app.domain.ledger import LedgerEvent, LedgerValidationError, replay_transactions

T0 = datetime(2026, 1, 10, 9, 30, tzinfo=UTC)


def ev(offset_days: int = 0, **kwargs) -> LedgerEvent:
    return LedgerEvent(
        business_time=T0 + timedelta(days=offset_days),
        **kwargs,
    )


def test_batch_buy_weighted_average_cost_includes_fees():
    events = [
        ev(0, id=1, tx_type=TransactionType.BUY, security_id=1, quantity=100, price=10, fee=5),
        ev(1, id=2, tx_type=TransactionType.BUY, security_id=1, quantity=100, price=12, fee=7),
    ]
    state = replay_transactions(events)
    pos = state.positions[1]
    assert pos.quantity == pytest.approx(200)
    assert pos.total_cost == pytest.approx(1005 + 1207)  # fee-inclusive
    assert pos.avg_cost == pytest.approx(2212 / 200)
    assert state.cash_flow == pytest.approx(-2212)
    assert state.fees == pytest.approx(12)
    assert state.realized_pnl == pytest.approx(0)


def test_partial_and_full_sell_realized_pnl():
    events = [
        ev(0, id=1, tx_type=TransactionType.BUY, security_id=1, quantity=100, price=10, fee=10),
        ev(1, id=2, tx_type=TransactionType.SELL, security_id=1, quantity=40, price=15, fee=5),
        ev(2, id=3, tx_type=TransactionType.SELL, security_id=1, quantity=60, price=8, fee=5),
    ]
    state = replay_transactions(events)
    pos = state.positions[1]
    avg_cost = 1010 / 100
    realized_1 = (40 * 15 - 5) - (40 * avg_cost)
    realized_2 = (60 * 8 - 5) - (60 * avg_cost)
    assert pos.quantity == pytest.approx(0)
    assert pos.total_cost == pytest.approx(0)
    assert pos.avg_cost == pytest.approx(0)
    assert state.realized_pnl == pytest.approx(realized_1 + realized_2)
    assert pos.realized_pnl == pytest.approx(realized_1 + realized_2)
    assert state.active_positions() == []
    assert state.cash_flow == pytest.approx(-1010 + (600 - 5) + (480 - 5))


def test_dividend_tax_and_split_and_rights():
    events = [
        ev(0, id=1, tx_type=TransactionType.BUY, security_id=1, quantity=100, price=10),
        ev(
            1, id=2, tx_type=TransactionType.DIVIDEND, security_id=1, quantity=100, price=0.5, tax=5
        ),
        ev(2, id=3, tx_type=TransactionType.SPLIT, security_id=1, quantity=0.3),  # 10送3
        ev(3, id=4, tx_type=TransactionType.RIGHTS, security_id=1, quantity=26, price=5, fee=2),
    ]
    state = replay_transactions(events)
    pos = state.positions[1]
    assert state.dividends == pytest.approx(45)
    assert pos.quantity == pytest.approx(156)  # 100 * 1.3 + 26
    assert pos.total_cost == pytest.approx(1000 + 26 * 5 + 2)
    assert pos.avg_cost == pytest.approx(pos.total_cost / 156)
    assert state.cash_flow == pytest.approx(-1000 + 45 - 132)
    assert state.fees == pytest.approx(7)  # dividend tax 5 + rights fee 2
    assert pos.total_cost == pytest.approx(state.total_cost)


def test_fee_and_adjustment_conventions():
    events = [
        ev(0, id=1, tx_type=TransactionType.BUY, security_id=1, quantity=100, price=10),
        ev(1, id=2, tx_type=TransactionType.FEE, security_id=None, fee=20),
        ev(2, id=3, tx_type=TransactionType.ADJUSTMENT, security_id=1, quantity=10, price=10),
    ]
    state = replay_transactions(events)
    pos = state.positions[1]
    assert state.cash_flow == pytest.approx(-1020)
    assert state.fees == pytest.approx(20)
    assert pos.quantity == pytest.approx(110)
    assert pos.total_cost == pytest.approx(1100)
    assert state.adjustments == pytest.approx(100)


def test_reversal_cancels_original_and_keeps_audit_rows():
    events = [
        ev(0, id=1, tx_type=TransactionType.BUY, security_id=1, quantity=100, price=10, fee=5),
        ev(1, id=2, tx_type=TransactionType.SELL, security_id=1, quantity=50, price=12, fee=3),
        ev(
            2,
            id=3,
            tx_type=TransactionType.REVERSAL,
            reverses_tx_id=2,
            security_id=1,
            quantity=50,
            price=12,
            fee=3,
        ),
    ]
    state = replay_transactions(events)
    assert state.transaction_count == 3
    assert state.active_transaction_count == 1  # only BUY remains effective
    assert state.positions[1].quantity == pytest.approx(100)
    assert state.positions[1].total_cost == pytest.approx(1005)
    assert state.realized_pnl == pytest.approx(0)
    assert state.fees == pytest.approx(5)
    assert state.cash_flow == pytest.approx(-1005)


def test_order_independence_and_precision():
    events = [
        ev(2, id=3, tx_type=TransactionType.BUY, security_id=1, quantity=3, price=10.01, fee=0.03),
        ev(0, id=1, tx_type=TransactionType.BUY, security_id=1, quantity=3, price=10.01, fee=0.03),
        ev(1, id=2, tx_type=TransactionType.BUY, security_id=1, quantity=1, price=10.01, fee=0.01),
    ]
    state = replay_transactions(events)
    assert state.positions[1].quantity == pytest.approx(7)
    assert state.positions[1].total_cost == pytest.approx(7 * 10.01 + 0.07, abs=1e-9)
    assert state.positions[1].avg_cost == pytest.approx((7 * 10.01 + 0.07) / 7)


def test_oversell_and_negative_adjustment_rejected():
    with pytest.raises(LedgerValidationError, match="超过当前持仓"):
        replay_transactions(
            [
                ev(0, id=1, tx_type=TransactionType.BUY, security_id=1, quantity=10, price=10),
                ev(1, id=2, tx_type=TransactionType.SELL, security_id=1, quantity=11, price=10),
            ]
        )
    with pytest.raises(LedgerValidationError, match="为负"):
        replay_transactions(
            [
                ev(0, id=1, tx_type=TransactionType.ADJUSTMENT, security_id=1, quantity=-1),
            ]
        )


def test_invalid_facts_rejected():
    with pytest.raises(LedgerValidationError, match="必须指定 security_id"):
        replay_transactions([ev(0, id=1, tx_type=TransactionType.BUY, quantity=1, price=10)])
    with pytest.raises(LedgerValidationError, match="必须大于 0"):
        replay_transactions(
            [ev(0, id=1, tx_type=TransactionType.BUY, security_id=1, quantity=0, price=10)]
        )
    with pytest.raises(LedgerValidationError, match="有限数字"):
        replay_transactions(
            [
                ev(
                    0,
                    id=1,
                    tx_type=TransactionType.BUY,
                    security_id=1,
                    quantity=float("nan"),
                    price=10,
                )
            ]
        )
    with pytest.raises(LedgerValidationError, match="不支持的流水类型"):
        replay_transactions([ev(0, id=1, tx_type="UNKNOWN", security_id=1)])
