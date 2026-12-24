"""DB-free unit tests for Phase O trading journal statistics (FIFO closed trades)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.journal import compute_journal_stats, range_start
from app.domain.ledger import LedgerEvent

BASE = datetime(2026, 1, 1, 9, 30, tzinfo=UTC)


def buy(i: int, qty: float, price: float, day: int = 0, fee: float = 0.0) -> LedgerEvent:
    return LedgerEvent(
        id=i,
        tx_type="BUY",
        security_id=1,
        quantity=qty,
        price=price,
        fee=fee,
        business_time=BASE + timedelta(days=day),
    )


def sell(i: int, qty: float, price: float, day: int, fee: float = 0.0) -> LedgerEvent:
    return LedgerEvent(
        id=i,
        tx_type="SELL",
        security_id=1,
        quantity=qty,
        price=price,
        fee=fee,
        business_time=BASE + timedelta(days=day),
    )


def test_fifo_matches_single_win_trade():
    events = [
        buy(1, 100, 10, day=0, fee=5),  # cost/share = 10.05
        sell(2, 100, 12, day=10, fee=6),
    ]
    stats = compute_journal_stats(events)
    assert stats.closed_trade_count == 1
    assert stats.winning_trades == 1 and stats.losing_trades == 0
    assert stats.win_rate_pct == pytest.approx(100.0)
    trade = stats.trades[0]
    assert trade.quantity == pytest.approx(100)
    assert trade.holding_days == 10
    # pnl = 100*12 - 6 - 100*10.05 = 1200-6-1005 = 189
    assert trade.pnl == pytest.approx(189.0)
    assert stats.realized_pnl == pytest.approx(189.0)
    assert stats.avg_holding_days == pytest.approx(10.0)
    assert stats.open_position_count == 0


def test_fifo_partial_exit_produces_two_lots_and_loss():
    events = [
        buy(1, 100, 10, day=0),  # 10.00
        buy(2, 100, 20, day=1),  # 20.00
        sell(3, 150, 15, day=5),  # consumes 100@10 (win) + 50@20 (loss)
    ]
    stats = compute_journal_stats(events)
    assert stats.closed_trade_count == 2
    by_entry = sorted(stats.trades, key=lambda t: t.entry_price)
    assert by_entry[0].quantity == pytest.approx(100) and by_entry[0].pnl == pytest.approx(500)
    assert by_entry[1].quantity == pytest.approx(50) and by_entry[1].pnl == pytest.approx(-250)
    assert stats.winning_trades == 1 and stats.losing_trades == 1
    assert stats.win_rate_pct == pytest.approx(50.0)
    assert stats.avg_win == pytest.approx(500.0)
    assert stats.avg_loss == pytest.approx(-250.0)
    assert stats.profit_loss_ratio == pytest.approx(2.0)
    assert stats.max_win == pytest.approx(500.0)
    assert stats.max_loss == pytest.approx(-250.0)
    assert stats.open_position_count == 1  # 50 shares of the second lot remain


def test_split_dilutes_cost_before_sell():
    events = [
        buy(1, 100, 10, day=0),
        LedgerEvent(
            id=2,
            tx_type="SPLIT",
            security_id=1,
            quantity=1.0,  # 10送10 -> 200 shares, cost/share 5
            business_time=BASE + timedelta(days=1),
        ),
        sell(3, 200, 6, day=3),  # pnl = 200*6 - 200*5 = 200
    ]
    stats = compute_journal_stats(events)
    assert stats.closed_trade_count == 1
    assert stats.trades[0].entry_price == pytest.approx(5.0)
    assert stats.realized_pnl == pytest.approx(200.0)


def test_reversed_facts_are_ignored():
    events = [
        buy(1, 100, 10, day=0),
        LedgerEvent(
            id=2,
            tx_type="REVERSAL",
            security_id=1,
            reverses_tx_id=1,
            business_time=BASE + timedelta(days=1),
        ),
        sell(3, 100, 12, day=2),
    ]
    stats = compute_journal_stats(events)
    # The reversed BUY is void, so the SELL has no lot to match -> no closed trade.
    assert stats.closed_trade_count == 0
    assert stats.realized_pnl == 0.0


def test_fee_ratio_and_turnover_and_dividends():
    events = [
        buy(1, 100, 10, day=0, fee=5),
        LedgerEvent(
            id=2,
            tx_type="DIVIDEND",
            security_id=1,
            quantity=100,
            price=0.5,
            business_time=BASE + timedelta(days=5),
        ),
        sell(3, 100, 11, day=10, fee=5),
    ]
    stats = compute_journal_stats(events)
    assert stats.dividends == pytest.approx(50.0)
    assert stats.total_fees == pytest.approx(10.0)
    assert stats.buy_turnover == pytest.approx(1000.0)
    assert stats.sell_turnover == pytest.approx(1100.0)
    assert stats.invested_cost == pytest.approx(1005.0)
    assert stats.fee_ratio_pct == pytest.approx(10.0 / 1000.0 * 100, rel=1e-3)
    assert stats.turnover_ratio == pytest.approx((1000 + 1100) / 1005, rel=1e-3)


def test_since_restricts_stats_to_recent_closed_trades():
    events = [
        buy(1, 100, 10, day=0),
        sell(2, 100, 12, day=10),  # closed 2026-01-11
        buy(3, 100, 10, day=100),
        sell(4, 100, 9, day=110),  # closed 2026-04-21
    ]
    full = compute_journal_stats(events)
    assert full.closed_trade_count == 2
    since = BASE + timedelta(days=60)
    scoped = compute_journal_stats(events, since=since)
    assert scoped.closed_trade_count == 1
    assert scoped.winning_trades == 0 and scoped.losing_trades == 1
    assert scoped.realized_pnl == pytest.approx(-100.0)


def test_range_start_modes():
    now = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
    assert range_start("ALL", now=now) is None
    assert range_start("1M", now=now) == now - timedelta(days=30)
    assert range_start("3M", now=now) == now - timedelta(days=90)
    assert range_start("6M", now=now) == now - timedelta(days=180)
    assert range_start("YTD", now=now) == datetime(2026, 1, 1, tzinfo=UTC)
    assert range_start("1Y", now=now) == now - timedelta(days=365)
    assert range_start("bogus", now=now) is None


def test_journal_stats_route_registered():
    from app.main import app

    assert "/api/v1/portfolio/journal-stats" in set(app.openapi()["paths"].keys())
