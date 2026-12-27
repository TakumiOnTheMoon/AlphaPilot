"""A18: unified periodic Markdown report builder."""

from __future__ import annotations

import pytest

from app.domain.report_builder import build_periodic_report


def test_periodic_report_full_and_graceful_degradation():
    portfolio = {
        "total_return_pct": 12.4,
        "max_drawdown_pct": 8.2,
        "sharpe_ratio": 1.35,
        "annualized_vol_pct": 15.1,
        "total_turnover": 0.42,
        "drawdowns": [{"start": "2025-03-01", "end": "2025-03-15", "drawdown_pct": 8.2}],
    }
    regime = {
        "current_regime": "bull_low_vol",
        "segments": [{"days": 40}, {"days": 20}],
        "attribution_by_regime": {"bull_low_vol": {"share_pct": 66.7}},
        "defensive_comparison": {"max_drawdown_improvement_pct": 2.5},
    }
    risk = {
        "portfolio_volatility": 14.2,
        "diversification_ratio": 1.15,
        "risk_contributions": [{"symbol": "A", "weight": 0.5, "rc_pct": 0.52}],
    }
    digest = {"resonance": [{"symbol": "600000", "long_count": 4}]}
    plan = {
        "orders": [
            {
                "side": "BUY",
                "symbol": "A",
                "trade_shares": 100,
                "drift_pct": 0.08,
                "estimated_amount": 1000,
            }
        ],
        "summary": {"order_count": 1, "total_estimated_cost": 3.5},
    }
    full = build_periodic_report(
        "monthly",
        portfolio_summary=portfolio,
        regime_summary=regime,
        risk_contrib=risk,
        digest_summary=digest,
        rebalance_plan=plan,
        as_of="2026-12-27",
    )
    md = full["markdown_report"]
    assert "月报" in full["title"] and "2026-12-27" in md
    for section in (
        "周期概览",
        "市场环境（Regime）",
        "组合风险占比（%RC）",
        "Top 3 回撤",
        "自选股多头共振",
        "下周期调仓建议",
    ):
        assert section in md
    assert "12.40%" in md and "bull_low_vol" in md and "600000" in md and "BUY A 100" in md
    assert "不构成投资建议" in md

    empty = build_periodic_report("weekly")
    assert "周报" in empty["title"]
    assert all("无数据" in lines[0] for lines in empty["sections"].values())
    assert "无数据" not in empty["notice"]

    with pytest.raises(ValueError):
        build_periodic_report("quarterly")
