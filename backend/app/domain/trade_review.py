"""Phase V Stage 1: pure-function deep trade-review analytics over FIFO closed trades.

Input = `ClosedTrade` records derived by `compute_journal_stats` from the append-only
ledger (FIFO matching, reversals skipped). Writes nothing; read-only derived statistics.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.journal import EPS, ClosedTrade

HOLDING_BUCKETS: tuple[tuple[str, int, int], ...] = (
    ("0天", 0, 0),
    ("1~3天", 1, 3),
    ("4~10天", 4, 10),
    ("11~30天", 11, 30),
    ("30天+", 31, 10**9),
)

TRADE_REVIEW_NOTE = (
    "交易复盘基于账本流水 FIFO 配对派生的已平仓交易（跳过冲正及被冲正流水），"
    "按月汇总净盈亏/胜率/笔数，按持仓天数分桶统计胜率与盈亏；"
    "连胜/连亏为按平仓时间排序的连续盈利/亏损笔数，盈亏比 = 平均盈利 / |平均亏损|。"
    "仅个人复盘辅助，不构成投资建议。"
)


@dataclass(frozen=True)
class BucketSpec:
    label: str
    min_days: int
    max_days: int


def _bucket_for(days: int) -> str:
    for label, low, high in HOLDING_BUCKETS:
        if low <= days <= high:
            return label
    return HOLDING_BUCKETS[-1][0]


def _summary_rows(trades: Sequence[ClosedTrade]) -> dict[str, Any]:
    count = len(trades)
    wins = [t.pnl for t in trades if t.pnl > EPS]
    losses = [t.pnl for t in trades if t.pnl < -EPS]
    avg_win = round(sum(wins) / len(wins), 2) if wins else 0.0
    avg_loss = round(sum(losses) / len(losses), 2) if losses else 0.0
    return {
        "trade_count": count,
        "win_count": len(wins),
        "loss_count": len(losses),
        "win_rate_pct": round(len(wins) / count * 100, 2) if count else None,
        "net_pnl": round(sum(t.pnl for t in trades), 2),
        "avg_pnl": round(sum(t.pnl for t in trades) / count, 2) if count else 0.0,
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "profit_loss_ratio": round(avg_win / abs(avg_loss), 2)
        if avg_win > EPS and avg_loss < -EPS
        else None,
        "max_win": round(max(wins), 2) if wins else 0.0,
        "max_loss": round(min(losses), 2) if losses else 0.0,
        "avg_holding_days": round(sum(t.holding_days for t in trades) / count, 2)
        if count
        else None,
    }


def compute_trade_review(trades: Sequence[ClosedTrade]) -> dict[str, Any]:
    """Derive monthly PnL, holding-day buckets, streaks and win/loss stats."""
    ordered = sorted(trades, key=lambda t: (t.close_time, t.open_time, t.security_id))
    overall = _summary_rows(ordered)

    monthly_groups: dict[str, list[ClosedTrade]] = {}
    for trade in ordered:
        monthly_groups.setdefault(trade.close_time.strftime("%Y-%m"), []).append(trade)
    monthly = []
    for month in sorted(monthly_groups):
        row = _summary_rows(monthly_groups[month])
        monthly.append({"month": month, **row})

    buckets: dict[str, list[ClosedTrade]] = {label: [] for label, _, _ in HOLDING_BUCKETS}
    for trade in ordered:
        buckets[_bucket_for(int(trade.holding_days))].append(trade)
    holding_buckets = []
    for label, low, high in HOLDING_BUCKETS:
        row = _summary_rows(buckets[label])
        holding_buckets.append(
            {
                "label": label,
                "min_days": low,
                "max_days": high if high < 10**9 else None,
                **row,
            }
        )

    cur_win = 0
    cur_loss = 0
    max_win_streak = 0
    max_loss_streak = 0
    for trade in ordered:
        if trade.pnl > EPS:
            cur_win += 1
            cur_loss = 0
            max_win_streak = max(max_win_streak, cur_win)
        elif trade.pnl < -EPS:
            cur_loss += 1
            cur_win = 0
            max_loss_streak = max(max_loss_streak, cur_loss)
        else:
            cur_win = 0
            cur_loss = 0

    return {
        "closed_trade_count": overall["trade_count"],
        "realized_pnl": overall["net_pnl"],
        "win_rate_pct": overall["win_rate_pct"],
        "avg_holding_days": overall["avg_holding_days"],
        "max_consecutive_wins": max_win_streak,
        "max_consecutive_losses": max_loss_streak,
        "avg_win": overall["avg_win"],
        "avg_loss": overall["avg_loss"],
        "profit_loss_ratio": overall["profit_loss_ratio"],
        "max_win": overall["max_win"],
        "max_loss": overall["max_loss"],
        "monthly": monthly,
        "holding_buckets": holding_buckets,
        "note": TRADE_REVIEW_NOTE,
    }
