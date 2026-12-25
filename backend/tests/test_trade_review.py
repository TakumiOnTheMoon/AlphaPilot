"""Phase V Stage 1: DB-free trade review analytics over FIFO closed trades."""

from __future__ import annotations

from datetime import UTC, datetime

from app.domain.journal import ClosedTrade
from app.domain.trade_review import compute_trade_review


def _trade(
    *,
    day: int,
    pnl: float,
    holding_days: int,
    security_id: int = 1,
    hour: int = 9,
) -> ClosedTrade:
    close = datetime(2026, 1, day, hour, 0, tzinfo=UTC)
    return ClosedTrade(
        security_id=security_id,
        open_time=close,
        close_time=close,
        quantity=100,
        entry_price=10.0,
        exit_price=10.0 + pnl / 100,
        pnl=pnl,
        fees=1.0,
        holding_days=holding_days,
        return_pct=round(pnl / 1000 * 100, 2),
    )


def test_compute_trade_review_monthly_buckets_streaks_and_ratios():
    trades = [
        _trade(day=5, pnl=100.0, holding_days=2, hour=1),
        _trade(day=6, pnl=200.0, holding_days=5, hour=2),
        _trade(day=7, pnl=-50.0, holding_days=0, hour=3),
        _trade(day=8, pnl=-80.0, holding_days=15, hour=4),
        _trade(day=9, pnl=-30.0, holding_days=35, hour=5),
        _trade(day=10, pnl=300.0, holding_days=40, hour=6),
        _trade(day=11, pnl=120.0, holding_days=7, hour=7),
        _trade(day=12, pnl=80.0, holding_days=22, hour=8),
        _trade(day=10, pnl=150.0, holding_days=12, hour=9, security_id=2),
    ]
    review = compute_trade_review(trades)
    assert review["closed_trade_count"] == 9
    assert review["realized_pnl"] == 790.0
    assert review["max_consecutive_wins"] == 4  # first two wins, then 3 losses, then 4 wins
    assert review["max_consecutive_losses"] == 3
    assert review["avg_win"] == 158.33  # 950 / 6
    assert review["avg_loss"] == -53.33  # -160 / 3
    assert review["profit_loss_ratio"] == 2.97
    assert review["max_win"] == 300.0
    assert review["max_loss"] == -80.0
    assert review["avg_holding_days"] == 15.33
    assert review["win_rate_pct"] == 66.67

    assert len(review["monthly"]) == 1
    month = review["monthly"][0]
    assert month["month"] == "2026-01"
    assert month["trade_count"] == 9
    assert month["net_pnl"] == 790.0

    buckets = {b["label"]: b for b in review["holding_buckets"]}
    assert set(buckets) == {"0天", "1~3天", "4~10天", "11~30天", "30天+"}
    assert buckets["0天"]["trade_count"] == 1
    assert buckets["0天"]["net_pnl"] == -50.0
    assert buckets["1~3天"]["trade_count"] == 1
    assert buckets["4~10天"]["trade_count"] == 2  # 5, 7
    assert buckets["11~30天"]["trade_count"] == 3  # 15, 22, 12
    assert buckets["30天+"]["trade_count"] == 2
    assert buckets["30天+"]["win_rate_pct"] == 50.0
    assert "不构成投资建议" in review["note"]


def test_compute_trade_review_empty_and_breakeven():
    empty = compute_trade_review([])
    assert empty["closed_trade_count"] == 0
    assert empty["win_rate_pct"] is None
    assert empty["profit_loss_ratio"] is None
    assert empty["max_consecutive_wins"] == 0 and empty["max_consecutive_losses"] == 0
    assert len(empty["holding_buckets"]) == 5
    assert empty["monthly"] == []

    zero = compute_trade_review([_trade(day=1, pnl=0.0, holding_days=1)])
    assert zero["closed_trade_count"] == 1
    assert zero["win_rate_pct"] == 0.0
    assert zero["max_consecutive_wins"] == 0 and zero["max_consecutive_losses"] == 0
