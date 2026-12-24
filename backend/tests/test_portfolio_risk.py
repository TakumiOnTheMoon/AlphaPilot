"""DB-free unit tests for Phase P portfolio risk check (monthly matrix + concentration + drawdown)."""

from __future__ import annotations

from datetime import date

import pytest

from app.domain.portfolio_risk import (
    RiskPosition,
    compute_concentration,
    compute_drawdown,
    compute_monthly_returns,
    compute_portfolio_risk,
)


def pos(
    sid: int,
    code: str,
    mv: float | None,
    *,
    qty: float = 100.0,
    cost: float = 1000.0,
    is_st: bool = False,
) -> RiskPosition:
    return RiskPosition(
        security_id=sid,
        code=code,
        name=f"股票{sid}",
        quantity=qty,
        total_cost=cost,
        market_value=mv,
        industry="银行",
        is_st=is_st,
        board_type="MAIN",
    )


def test_concentration_cr_and_hhi():
    positions = [pos(1, "600001", 500.0), pos(2, "600002", 300.0), pos(3, "600003", 200.0)]
    c = compute_concentration(positions)
    assert c.total_market_value == pytest.approx(1000.0)
    assert c.cr1_pct == pytest.approx(50.0)
    assert c.cr3_pct == pytest.approx(100.0)
    assert c.hhi == pytest.approx(0.25 + 0.09 + 0.04, abs=1e-4)
    assert [p.code for p in c.top_positions] == ["600001", "600002", "600003"]


def test_concentration_ignores_unvalued_positions():
    positions = [pos(1, "600001", None), pos(2, "600002", 0.0)]
    c = compute_concentration(positions)
    assert c.total_market_value == 0.0
    assert c.hhi is None
    assert c.cr1_pct == 0.0


def test_drawdown_max_current_and_recovery():
    series = [
        (date(2026, 1, 2), 100.0),
        (date(2026, 1, 20), 120.0),  # peak
        (date(2026, 2, 10), 90.0),  # trough: dd = (120-90)/120 = 25%
        (date(2026, 2, 20), 125.0),  # recovered
        (date(2026, 3, 10), 100.0),  # current dd = (125-100)/125 = 20%
    ]
    info = compute_drawdown(series)
    assert info.max_drawdown_pct == pytest.approx(25.0)
    assert info.max_drawdown_start == date(2026, 1, 20)
    assert info.max_drawdown_trough == date(2026, 2, 10)
    assert info.recovered is True
    assert info.recovery_days == 10
    assert info.current_drawdown_pct == pytest.approx(20.0)


def test_drawdown_not_recovered_reports_elapsed_days():
    series = [
        (date(2026, 1, 2), 100.0),
        (date(2026, 1, 20), 120.0),
        (date(2026, 3, 10), 96.0),  # dd = 20%, still below peak
        (date(2026, 3, 20), 100.0),  # still below 120 peak
    ]
    info = compute_drawdown(series)
    assert info.max_drawdown_pct == pytest.approx(20.0)
    assert info.recovered is False
    # Not yet recovered: elapsed calendar days since the trough.
    assert info.recovery_days == (date(2026, 3, 20) - date(2026, 3, 10)).days
    assert info.current_drawdown_pct == pytest.approx((120.0 - 100.0) / 120.0 * 100, abs=0.01)


def test_monthly_returns_anchored_to_invested_cost():
    equity = [
        (date(2026, 1, 5), 1020.0),
        (date(2026, 1, 28), 1100.0),
        (date(2026, 2, 10), 1000.0),
        (date(2026, 2, 27), 1210.0),
    ]
    cells = compute_monthly_returns(equity, invested_cost=1000.0)
    assert [(c.year, c.month) for c in cells] == [(2026, 1), (2026, 2)]
    assert cells[0].return_pct == pytest.approx(10.0)  # 1100 vs 1000 anchor
    assert cells[1].return_pct == pytest.approx(10.0)  # 1210 vs 1100
    assert cells[1].start_equity == pytest.approx(1100.0)
    assert cells[1].end_equity == pytest.approx(1210.0)


def test_monthly_returns_skip_first_month_without_anchor():
    equity = [
        (date(2026, 1, 5), 1000.0),
        (date(2026, 1, 28), 1050.0),
        (date(2026, 2, 27), 1102.5),
    ]
    cells = compute_monthly_returns(equity)  # no anchor -> Jan end (1050) anchors Feb
    assert len(cells) == 1
    assert (cells[0].year, cells[0].month) == (2026, 2)
    assert cells[0].start_equity == pytest.approx(1050.0)
    assert cells[0].return_pct == pytest.approx(5.0)


def test_risk_hints_concentration_cash_drawdown_and_st():
    positions = [
        pos(1, "600001", 600.0, is_st=True),  # 60% single position
        pos(2, "600002", 300.0),
        pos(3, "600003", 100.0),
    ]
    result = compute_portfolio_risk(
        positions,
        cash=10.0,
        equity_series=[(date(2026, 1, 2), 1000.0), (date(2026, 1, 20), 800.0)],
        invested_cost=1000.0,
    )
    codes = {h.code for h in result.hints}
    assert "single_position_concentration" in codes
    assert "top3_concentration" in codes
    assert "cash_low" in codes
    assert "drawdown_high" in codes
    assert "st_exposure" in codes
    assert result.concentrated is True
    assert result.cr1_pct == pytest.approx(60.0)
    # Hints are observation only, never buy/sell advice wording.
    for hint in result.hints:
        assert "买入" not in hint.message and "卖出" not in hint.message


def test_risk_hints_empty_when_well_diversified():
    positions = [pos(i, f"60000{i}", 50.0) for i in range(1, 21)]
    result = compute_portfolio_risk(
        positions,
        cash=500.0,
        equity_series=[(date(2026, 1, 2), 1000.0), (date(2026, 1, 20), 1010.0)],
        invested_cost=1000.0,
    )
    assert {h.code for h in result.hints} == set()
    assert result.hhi is not None and result.hhi == pytest.approx(1.0 / 20, abs=1e-4)
    assert result.cash_share_pct == pytest.approx(500.0 / 1500.0 * 100, abs=0.01)


def test_risk_report_route_registered():
    from app.main import app

    assert "/api/v1/portfolio/risk-report" in set(app.openapi()["paths"].keys())
