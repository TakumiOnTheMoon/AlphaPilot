"""DB-free unit tests for Phase Q multi-account summary derivation (pure functions)."""

from __future__ import annotations

import pytest

from app.domain.portfolio_accounts import (
    account_summary,
    aggregate_account_summaries,
)


def test_account_summary_derives_net_value_and_returns():
    s = account_summary(
        account_id=1,
        name="华泰主账户",
        broker_label="华泰证券",
        position_count=2,
        transaction_count=3,
        active_transaction_count=3,
        total_market_value=12000.0,
        total_cost=10000.0,
        cash=-8000.0,
        realized_pnl=500.0,
        unrealized_pnl=2000.0,
        dividends=100.0,
        fees=30.0,
        invested_cost=18000.0,
    )
    assert s.net_value == pytest.approx(4000.0)
    assert s.total_return == pytest.approx(2600.0)  # 500 + 100 + 2000
    assert s.total_return_pct == pytest.approx(round(2600.0 / 18000.0 * 100, 2))
    assert s.position_ratio_pct == pytest.approx(round(12000.0 / 4000.0 * 100, 2))
    assert s.valuation_complete is True


def test_account_summary_unvalued_position_falls_back_to_cost():
    s = account_summary(
        account_id=2,
        name="定投长线账户",
        position_count=1,
        total_market_value=0.0,
        total_cost=5000.0,
        cash=1000.0,
        realized_pnl=0.0,
        unrealized_pnl=None,
        dividends=0.0,
        valuation_complete=False,
    )
    assert s.unrealized_pnl is None
    assert s.valuation_complete is False
    assert s.net_value == pytest.approx(6000.0)  # cost + cash
    assert s.total_return == pytest.approx(0.0)
    assert s.total_return_pct is None
    assert s.position_ratio_pct == pytest.approx(0.0)


def test_aggregate_all_view_sums_accounts():
    a = account_summary(
        account_id=1,
        name="A",
        position_count=1,
        transaction_count=2,
        active_transaction_count=2,
        total_market_value=1000.0,
        total_cost=900.0,
        cash=-900.0,
        realized_pnl=50.0,
        unrealized_pnl=100.0,
        dividends=10.0,
        fees=5.0,
        invested_cost=1000.0,
    )
    b = account_summary(
        account_id=2,
        name="B",
        position_count=2,
        transaction_count=4,
        active_transaction_count=4,
        total_market_value=2000.0,
        total_cost=1800.0,
        cash=-1800.0,
        realized_pnl=0.0,
        unrealized_pnl=200.0,
        dividends=0.0,
        fees=8.0,
        invested_cost=2000.0,
    )
    agg = aggregate_account_summaries([a, b], invested_cost=3000.0)
    assert agg.account_count == 2
    assert agg.position_count == 3
    assert agg.transaction_count == 6
    assert agg.total_market_value == pytest.approx(3000.0)
    assert agg.cash == pytest.approx(-2700.0)
    assert agg.net_value == pytest.approx(300.0)
    assert agg.total_return == pytest.approx(360.0)  # 50+10+100 + 0+0+200
    assert agg.total_return_pct == pytest.approx(12.0)
    assert agg.position_ratio_pct == pytest.approx(round(3000.0 / 300.0 * 100, 2))
    assert agg.valuation_complete is True
    assert [x.name for x in agg.accounts] == ["A", "B"]


def test_aggregate_with_unvalued_account_marks_incomplete():
    a = account_summary(
        account_id=1, name="A", total_market_value=100.0, cash=0.0, unrealized_pnl=0.0
    )
    b = account_summary(
        account_id=2,
        name="B",
        total_cost=200.0,
        cash=10.0,
        unrealized_pnl=None,
        valuation_complete=False,
    )
    agg = aggregate_account_summaries([a, b], invested_cost=300.0)
    assert agg.valuation_complete is False
    assert agg.unrealized_pnl is None
    # Any unvalued account makes the aggregate fall back to total_cost + cash (0 + 200 + 10).
    assert agg.net_value == pytest.approx(210.0)


def test_aggregate_empty_returns_zero_summary():
    agg = aggregate_account_summaries([])
    assert agg.account_count == 0
    assert agg.net_value == 0.0
    assert agg.total_return_pct is None


def test_phase_q1_routes_registered_and_model_table():
    from app.db.models import PortfolioAccount
    from app.main import app

    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/portfolio/accounts" in paths
    assert "/api/v1/portfolio/summary" in paths
    assert PortfolioAccount.__tablename__ == "portfolio_accounts"
    cols = {c.name for c in PortfolioAccount.__table__.columns}
    assert {
        "id",
        "name",
        "broker_label",
        "currency",
        "is_default",
        "note",
        "created_at",
    } <= cols
