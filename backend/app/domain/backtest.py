"""Deterministic strategy & minimal backtest engine (Phase G; ADR-0004 look-ahead guard).

Pure-function simulation on historical bars only:
- Whitelisted strategies (MA_CROSS / MOMENTUM), no eval/exec or dynamic code.
- Signal at T close uses strictly `is_point_in_time_available` data (disclosed_at <= as_of).
- Fill at T+1 open with configurable commission and slippage, whole 100-share lots.
- Results are saved ONLY in `backtest_runs` (simulation) — never in `ledger_transactions`.
- Historical simulation only; does not guarantee future returns (R3/R4).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from enum import StrEnum
from typing import Any

from app.domain.quality import is_point_in_time_available

TRADING_DAYS_PER_YEAR = 252
LOT_SIZE = 100
SIGNAL_DISCLOSURE_TIME = time(
    9, 0
)  # 17:00 Asia/Shanghai == 09:00 UTC (conservative close disclosure)

SIMULATION_NOTICE = (
    "历史模拟结果（Simulation / Mock Data），仅用于研究与辅助分析；"
    "不构成未来收益保证或投资建议，不接入券商交易，也不写入真实账本。"
)


class StrategyName(StrEnum):
    MA_CROSS = "MA_CROSS"
    MOMENTUM = "MOMENTUM"


STRATEGY_SCHEMAS: dict[str, dict[str, Any]] = {
    StrategyName.MA_CROSS.value: {
        "description": "双均线交叉：快线上穿慢线满仓，下穿清仓（T 日收盘信号，T+1 开盘成交）。",
        "parameters": {
            "fast_window": {"type": "integer", "minimum": 2, "maximum": 60, "default": 5},
            "slow_window": {"type": "integer", "minimum": 3, "maximum": 200, "default": 20},
        },
    },
    StrategyName.MOMENTUM.value: {
        "description": "N 日动量突破：过去 N 日涨幅达到阈值满仓，否则清仓（T+1 开盘成交）。",
        "parameters": {
            "lookback_window": {"type": "integer", "minimum": 2, "maximum": 120, "default": 10},
            "threshold_pct": {"type": "number", "minimum": 0.1, "maximum": 100, "default": 2.0},
        },
    },
}


@dataclass(frozen=True)
class BacktestBar:
    id: int
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    business_time: date | None = None
    quality_status: str = "ok"
    is_conflict: bool = False
    disclosed_at: datetime | None = None
    source: str = "mock"
    source_version: str | None = None
    revision: int = 0


@dataclass(frozen=True)
class SimulatedTrade:
    side: str
    signal_date: date
    fill_date: date
    fill_price: float
    quantity: int
    gross: float
    fee: float
    slippage_cost: float
    cash_after: float
    realized_pnl: float | None = None


@dataclass
class BacktestMetrics:
    total_return_pct: float = 0.0
    annualized_return_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    trade_count: int = 0
    win_rate_pct: float = 0.0
    final_cash: float = 0.0
    bar_count: int = 0
    skipped_quality_bars: int = 0
    start_date: date | None = None
    end_date: date | None = None


@dataclass
class BacktestResult:
    strategy: str
    params: dict[str, Any]
    metrics: BacktestMetrics
    equity_curve: list[dict[str, Any]] = field(default_factory=list)
    trades: list[SimulatedTrade] = field(default_factory=list)
    data_source: str = "mock"
    fee_rate: float = 0.0003
    slippage_bps: float = 5.0
    notice: str = SIMULATION_NOTICE


def validate_backtest_params(strategy: str, params: dict[str, Any]) -> dict[str, Any]:
    """Strict whitelist validation; reject unknown keys, invalid ranges and code strings."""
    if strategy not in STRATEGY_SCHEMAS:
        raise ValueError(f"不支持的策略: {strategy}")
    schema = STRATEGY_SCHEMAS[strategy]["parameters"]
    unknown = set(params) - set(schema)
    if unknown:
        raise ValueError(f"策略 {strategy} 不支持参数: {', '.join(sorted(unknown))}")
    result: dict[str, Any] = {}
    for key, spec in schema.items():
        value = params.get(key, spec["default"])
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"参数 {key} 必须是数字")
        if value < spec["minimum"] or value > spec["maximum"]:
            raise ValueError(f"参数 {key} 超出范围 [{spec['minimum']}, {spec['maximum']}]")
        result[key] = int(value) if spec["type"] == "integer" else float(value)
    if strategy == StrategyName.MA_CROSS.value and result["fast_window"] >= result["slow_window"]:
        raise ValueError("fast_window 必须小于 slow_window")
    return result


def generate_signal(strategy: str, params: dict[str, Any], visible_closes: list[float]) -> int:
    """Return target exposure (1=long, 0=flat) using ONLY visible (point-in-time) closes."""
    if strategy == StrategyName.MA_CROSS.value:
        fast, slow = int(params["fast_window"]), int(params["slow_window"])
        if len(visible_closes) < slow:
            return 0
        fast_ma = sum(visible_closes[-fast:]) / fast
        slow_ma = sum(visible_closes[-slow:]) / slow
        return 1 if fast_ma > slow_ma else 0
    if strategy == StrategyName.MOMENTUM.value:
        lookback = int(params["lookback_window"])
        threshold = float(params["threshold_pct"])
        if len(visible_closes) < lookback + 1:
            return 0
        base = visible_closes[-lookback - 1]
        if base <= 0:
            return 0
        change_pct = (visible_closes[-1] - base) / base * 100
        return 1 if change_pct >= threshold else 0
    raise ValueError(f"不支持的策略: {strategy}")


def run_backtest(
    bars: list[BacktestBar],
    *,
    strategy: str,
    params: dict[str, Any] | None = None,
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0003,
    slippage_bps: float = 5.0,
    start: date | None = None,
    end: date | None = None,
    data_source: str = "mock",
) -> BacktestResult:
    """Replay deterministic bars with strict T-signal / T+1-open fill semantics."""
    validated = validate_backtest_params(strategy, params or {})
    if initial_cash <= 0 or fee_rate < 0 or slippage_bps < 0:
        raise ValueError("initial_cash 必须 > 0，fee_rate/slippage_bps 不能为负")

    selected = sorted(
        [
            b
            for b in bars
            if (start is None or b.trade_date >= start) and (end is None or b.trade_date <= end)
        ],
        key=lambda b: (b.trade_date, b.id),
    )

    cash = float(initial_cash)
    position = 0
    avg_cost = 0.0
    pending_target: int | None = None
    visible_closes: list[float] = []
    equity_curve: list[dict[str, Any]] = []
    trades: list[SimulatedTrade] = []
    skipped = 0
    wins = 0
    sell_count = 0
    prev_date: date | None = None

    for bar in selected:
        if bar.quality_status != "ok" or bar.is_conflict:
            skipped += 1
            continue
        as_of = datetime.combine(bar.trade_date, SIGNAL_DISCLOSURE_TIME, tzinfo=UTC)
        if not is_point_in_time_available(
            bar.disclosed_at, bar.business_time or bar.trade_date, as_of
        ):
            skipped += 1
            continue
        if bar.open <= 0:
            skipped += 1
            continue

        # Execute yesterday's signal at today's open (T signal -> T+1 open fill).
        if pending_target is not None and pending_target != (1 if position > 0 else 0):
            slip = slippage_bps / 10000.0
            if pending_target == 1 and position == 0:
                fill_price = bar.open * (1 + slip)
                qty = (int(cash / (fill_price * (1 + fee_rate))) // LOT_SIZE) * LOT_SIZE
                if qty > 0:
                    gross = qty * fill_price
                    fee = gross * fee_rate
                    cash -= gross + fee
                    position = qty
                    avg_cost = (gross + fee) / qty
                    trades.append(
                        SimulatedTrade(
                            side="BUY",
                            signal_date=prev_date or bar.trade_date,
                            fill_date=bar.trade_date,
                            fill_price=round(fill_price, 4),
                            quantity=qty,
                            gross=round(gross, 2),
                            fee=round(fee, 2),
                            slippage_cost=round(qty * bar.open * slip, 2),
                            cash_after=round(cash, 2),
                        )
                    )
            elif pending_target == 0 and position > 0:
                fill_price = bar.open * (1 - slip)
                qty = position
                gross = qty * fill_price
                fee = gross * fee_rate
                cash += gross - fee
                realized = (gross - fee) - avg_cost * qty
                if realized > 0:
                    wins += 1
                sell_count += 1
                trades.append(
                    SimulatedTrade(
                        side="SELL",
                        signal_date=prev_date or bar.trade_date,
                        fill_date=bar.trade_date,
                        fill_price=round(fill_price, 4),
                        quantity=qty,
                        gross=round(gross, 2),
                        fee=round(fee, 2),
                        slippage_cost=round(qty * bar.open * slip, 2),
                        cash_after=round(cash, 2),
                        realized_pnl=round(realized, 2),
                    )
                )
                position = 0
                avg_cost = 0.0

        # Signal at T close from strictly visible bars only (no future bars).
        visible_closes.append(bar.close)
        pending_target = generate_signal(strategy, validated, visible_closes)
        equity = cash + position * bar.close
        equity_curve.append(
            {
                "date": bar.trade_date.isoformat(),
                "equity": round(equity, 2),
                "cash": round(cash, 2),
                "position": position,
                "close": bar.close,
            }
        )
        prev_date = bar.trade_date

    peak = 0.0
    max_dd = 0.0
    for point in equity_curve:
        eq = point["equity"]
        peak = max(peak, eq)
        if peak > 0:
            max_dd = max(max_dd, (peak - eq) / peak * 100)
    final_cash = equity_curve[-1]["equity"] if equity_curve else float(initial_cash)
    total_return = (final_cash - initial_cash) / initial_cash * 100
    n_days = len(equity_curve)
    annualized = (
        ((final_cash / initial_cash) ** (TRADING_DAYS_PER_YEAR / n_days) - 1) * 100
        if n_days > 0 and final_cash > 0
        else 0.0
    )
    metrics = BacktestMetrics(
        total_return_pct=round(total_return, 2),
        annualized_return_pct=round(annualized, 2),
        max_drawdown_pct=round(max_dd, 2),
        trade_count=len(trades),
        win_rate_pct=round(wins / sell_count * 100, 2) if sell_count > 0 else 0.0,
        final_cash=round(final_cash, 2),
        bar_count=n_days,
        skipped_quality_bars=skipped,
        start_date=date.fromisoformat(equity_curve[0]["date"]) if equity_curve else None,
        end_date=date.fromisoformat(equity_curve[-1]["date"]) if equity_curve else None,
    )
    return BacktestResult(
        strategy=strategy,
        params=validated,
        metrics=metrics,
        equity_curve=equity_curve,
        trades=trades,
        data_source=data_source,
        fee_rate=fee_rate,
        slippage_bps=slippage_bps,
    )
