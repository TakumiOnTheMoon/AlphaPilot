"""Deterministic strategy & realistic backtest engine (Phase G/H; ADR-0004 look-ahead guard).

Pure-function simulation on historical bars only:
- Whitelisted strategies (MA_CROSS / MOMENTUM), no eval/exec or dynamic code.
- Signal at T close uses strictly `is_point_in_time_available` data (disclosed_at <= as_of).
- Fill at T+1 open with A-share rules (T+1 sell, price limits, suspended skip) and full
  fee model (commission+min, stamp tax sell-only, transfer fee, slippage).
- Optional benchmark (buy & hold) and in-sample/out-of-sample split reporting.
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
SIGNAL_DISCLOSURE_TIME = time(9, 0)  # 17:00 Asia/Shanghai == 09:00 UTC

SIMULATION_NOTICE = (
    "历史模拟结果（Simulation / Mock Data），仅用于研究与辅助分析；"
    "不构成未来收益保证或投资建议，不接入券商交易，也不写入真实账本。"
)

DEFAULT_MARKET_RULES: dict[str, Any] = {
    "enable_t_plus_one": True,
    "enable_price_limits": True,
    "limit_up_pct": 10.0,
    "limit_down_pct": 10.0,
    "skip_suspended": True,
}
DEFAULT_FEE_MODEL: dict[str, Any] = {
    "commission_rate": 0.0003,
    "min_commission": 5.0,
    "stamp_tax_rate": 0.0005,
    "transfer_fee_rate": 0.00001,
    "slippage_bps": 5.0,
}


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
    commission: float = 0.0
    stamp_tax: float = 0.0
    transfer_fee: float = 0.0


@dataclass(frozen=True)
class SimulatedBlock:
    reason: str
    side: str
    signal_date: date
    fill_date: date
    detail: str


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
    blocked_count: int = 0
    blocked_by_reason: dict[str, int] = field(default_factory=dict)
    start_date: date | None = None
    end_date: date | None = None


@dataclass
class BenchmarkComparison:
    security_id: int
    total_return_pct: float = 0.0
    annualized_return_pct: float = 0.0
    max_drawdown_pct: float = 0.0
    excess_return_pct: float = 0.0
    curve: list[dict[str, Any]] = field(default_factory=list)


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
    market_rules: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_MARKET_RULES))
    fee_model: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_FEE_MODEL))
    benchmark: BenchmarkComparison | None = None
    split_config: dict[str, Any] = field(default_factory=dict)
    in_sample_metrics: BacktestMetrics | None = None
    oos_metrics: BacktestMetrics | None = None
    blocked_signals: list[SimulatedBlock] = field(default_factory=list)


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


def validate_market_rules(rules: dict[str, Any] | None) -> dict[str, Any]:
    merged = {**DEFAULT_MARKET_RULES, **(rules or {})}
    unknown = set(merged) - set(DEFAULT_MARKET_RULES)
    if unknown:
        raise ValueError(f"不支持的 A 股规则字段: {', '.join(sorted(unknown))}")
    for key in ("enable_t_plus_one", "enable_price_limits", "skip_suspended"):
        if not isinstance(merged[key], bool):
            raise ValueError(f"{key} 必须是布尔值")
    for key in ("limit_up_pct", "limit_down_pct"):
        v = merged[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not (0 < v <= 100):
            raise ValueError(f"{key} 必须在 (0, 100] 之间")
    return merged


def validate_fee_model(
    model: dict[str, Any] | None, *, fee_rate: float, slippage_bps: float
) -> dict[str, Any]:
    merged = {
        **{
            k: v
            for k, v in DEFAULT_FEE_MODEL.items()
            if k not in ("commission_rate", "slippage_bps")
        },
        "commission_rate": fee_rate,
        "slippage_bps": slippage_bps,
        **(model or {}),
    }
    if model and "commission_rate" not in model:
        merged["commission_rate"] = fee_rate
    if model and "slippage_bps" not in model:
        merged["slippage_bps"] = slippage_bps
    unknown = set(merged) - set(DEFAULT_FEE_MODEL)
    if unknown:
        raise ValueError(f"不支持的费用模型字段: {', '.join(sorted(unknown))}")
    for key in DEFAULT_FEE_MODEL:
        v = merged[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
            raise ValueError(f"{key} 必须为非负数字")
    return merged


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


def _compute_metrics(
    equity_curve: list[dict[str, Any]],
    trades: list[SimulatedTrade],
    initial_cash: float,
    *,
    skipped: int = 0,
    blocked: list[SimulatedBlock] | None = None,
) -> BacktestMetrics:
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
    sells = [t for t in trades if t.side == "SELL"]
    wins = sum(1 for t in sells if (t.realized_pnl or 0) > 0)
    by_reason: dict[str, int] = {}
    for b in blocked or []:
        by_reason[b.reason] = by_reason.get(b.reason, 0) + 1
    return BacktestMetrics(
        total_return_pct=round(total_return, 2),
        annualized_return_pct=round(annualized, 2),
        max_drawdown_pct=round(max_dd, 2),
        trade_count=len(trades),
        win_rate_pct=round(wins / len(sells) * 100, 2) if sells else 0.0,
        final_cash=round(final_cash, 2),
        bar_count=n_days,
        skipped_quality_bars=skipped,
        blocked_count=len(blocked or []),
        blocked_by_reason=by_reason,
        start_date=date.fromisoformat(equity_curve[0]["date"]) if equity_curve else None,
        end_date=date.fromisoformat(equity_curve[-1]["date"]) if equity_curve else None,
    )


def _trusted_bars(
    bars: list[BacktestBar], *, start: date | None, end: date | None
) -> list[BacktestBar]:
    return sorted(
        [
            b
            for b in bars
            if (start is None or b.trade_date >= start)
            and (end is None or b.trade_date <= end)
            and b.quality_status == "ok"
            and not b.is_conflict
            and b.disclosed_at is not None
            and is_point_in_time_available(
                b.disclosed_at,
                b.business_time or b.trade_date,
                datetime.combine(b.trade_date, SIGNAL_DISCLOSURE_TIME, tzinfo=UTC),
            )
        ],
        key=lambda b: (b.trade_date, b.id),
    )


def _compute_benchmark(
    security_id: int, bars: list[BacktestBar], initial_cash: float, fee_model: dict[str, Any]
) -> BenchmarkComparison:
    trusted = [b for b in _trusted_bars(bars, start=None, end=None) if b.open > 0 and b.volume > 0]
    if not trusted:
        return BenchmarkComparison(security_id=security_id)
    first = trusted[0]
    slip = fee_model["slippage_bps"] / 10000.0
    fill_price = first.open * (1 + slip)
    qty = (
        int(initial_cash / (fill_price * (1 + fee_model["commission_rate"]))) // LOT_SIZE
    ) * LOT_SIZE
    gross = qty * fill_price
    commission = max(gross * fee_model["commission_rate"], fee_model["min_commission"])
    transfer = gross * fee_model["transfer_fee_rate"]
    cash = initial_cash - gross - commission - transfer
    curve = [{"date": first.trade_date.isoformat(), "equity": round(cash + qty * first.close, 2)}]
    for b in trusted[1:]:
        curve.append({"date": b.trade_date.isoformat(), "equity": round(cash + qty * b.close, 2)})
    m = _compute_metrics(curve, [], initial_cash)
    return BenchmarkComparison(
        security_id=security_id,
        total_return_pct=m.total_return_pct,
        annualized_return_pct=m.annualized_return_pct,
        max_drawdown_pct=m.max_drawdown_pct,
        curve=curve,
    )


def _execute_fill(
    *,
    side: str,
    bar: BacktestBar,
    signal_date: date,
    cash: float,
    position: int,
    avg_cost: float,
    fees: dict[str, Any],
    slip: float,
    trades: list[SimulatedTrade],
) -> tuple[float, int, float, date | None]:
    buy_date: date | None = None
    if side == "BUY" and position == 0:
        fill_price = bar.open * (1 + slip)
        qty = (
            int(cash / (fill_price * (1 + fees["commission_rate"] + fees["transfer_fee_rate"])))
            // LOT_SIZE
        ) * LOT_SIZE
        if qty <= 0:
            return cash, position, avg_cost, buy_date
        gross = qty * fill_price
        commission = max(gross * fees["commission_rate"], fees["min_commission"])
        stamp_tax = 0.0
        transfer_fee = gross * fees["transfer_fee_rate"]
        total_fee = commission + stamp_tax + transfer_fee
        cash -= gross + total_fee
        position = qty
        avg_cost = (gross + total_fee) / qty
        buy_date = bar.trade_date
        realized = None
    elif side == "SELL" and position > 0:
        fill_price = bar.open * (1 - slip)
        qty = position
        gross = qty * fill_price
        commission = max(gross * fees["commission_rate"], fees["min_commission"])
        stamp_tax = gross * fees["stamp_tax_rate"]
        transfer_fee = gross * fees["transfer_fee_rate"]
        total_fee = commission + stamp_tax + transfer_fee
        cash += gross - total_fee
        realized = (gross - total_fee) - avg_cost * qty
        position = 0
        avg_cost = 0.0
    else:
        return cash, position, avg_cost, buy_date
    trades.append(
        SimulatedTrade(
            side=side,
            signal_date=signal_date,
            fill_date=bar.trade_date,
            fill_price=round(fill_price, 4),
            quantity=qty,
            gross=round(gross, 2),
            fee=round(total_fee, 2),
            slippage_cost=round(qty * bar.open * slip, 2),
            cash_after=round(cash, 2),
            realized_pnl=round(realized, 2) if realized is not None else None,
            commission=round(commission, 2),
            stamp_tax=round(stamp_tax, 2),
            transfer_fee=round(transfer_fee, 2),
        )
    )
    return cash, position, avg_cost, buy_date


def _check_block(
    side: str,
    bar: BacktestBar,
    prev_close: float | None,
    buy_date: date | None,
    rules: dict[str, Any],
) -> tuple[str, str]:
    """Return (reason, detail) if an order must be blocked by A-share trading rules."""
    reason = ""
    detail = ""
    if rules["enable_price_limits"] and prev_close:
        upper = prev_close * (1 + rules["limit_up_pct"] / 100.0)
        lower = prev_close * (1 - rules["limit_down_pct"] / 100.0)
        if side == "BUY" and bar.open >= upper - 1e-9:
            reason, detail = "LIMIT_UP_BLOCKED", f"开盘 {bar.open:.2f} 触及涨停 {upper:.2f}"
        if side == "SELL" and bar.open <= lower + 1e-9:
            reason, detail = "LIMIT_DOWN_BLOCKED", f"开盘 {bar.open:.2f} 触及跌停 {lower:.2f}"
    if not reason and side == "SELL" and rules["enable_t_plus_one"] and buy_date == bar.trade_date:
        reason, detail = "T_PLUS_ONE_BLOCKED", "当日买入份额次日方可卖出"
    return reason, detail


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
    market_rules: dict[str, Any] | None = None,
    fee_model: dict[str, Any] | None = None,
    benchmark_bars: list[BacktestBar] | None = None,
    benchmark_security_id: int | None = None,
    split_date: date | None = None,
    in_sample_ratio: float | None = None,
) -> BacktestResult:
    """Replay deterministic bars with strict T-signal / T+1-open fill and A-share realism."""
    validated = validate_backtest_params(strategy, params or {})
    rules = validate_market_rules(market_rules)
    fees = validate_fee_model(fee_model, fee_rate=fee_rate, slippage_bps=slippage_bps)
    if initial_cash <= 0 or fee_rate < 0 or slippage_bps < 0:
        raise ValueError("initial_cash 必须 > 0，fee_rate/slippage_bps 不能为负")
    if split_date is not None and in_sample_ratio is not None:
        raise ValueError("split_date 与 in_sample_ratio 不能同时指定")
    if in_sample_ratio is not None and not (0 < in_sample_ratio < 1):
        raise ValueError("in_sample_ratio 必须在 (0, 1) 之间")

    selected = _trusted_bars(bars, start=start, end=end)
    pre_filtered = sum(
        1
        for b in bars
        if (start is None or b.trade_date >= start)
        and (end is None or b.trade_date <= end)
        and b not in selected
    )
    cash = float(initial_cash)
    position = 0
    avg_cost = 0.0
    buy_date: date | None = None
    prev_close: float | None = None
    prev_date: date | None = None
    pending_target: int | None = None
    visible_closes: list[float] = []
    equity_curve: list[dict[str, Any]] = []
    trades: list[SimulatedTrade] = []
    blocked: list[SimulatedBlock] = []
    skipped = 0
    slip = fees["slippage_bps"] / 10000.0

    for bar in selected:
        if bar.open <= 0 or (rules["skip_suspended"] and bar.volume <= 0):
            skipped += 1
            if rules["skip_suspended"] and bar.volume <= 0:
                side = "BUY" if pending_target == 1 else "SELL"
                blocked.append(
                    SimulatedBlock(
                        reason="SUSPENDED_SKIPPED",
                        side=side,
                        signal_date=prev_date or bar.trade_date,
                        fill_date=bar.trade_date,
                        detail=f"volume={bar.volume} 无成交，跳过撮合",
                    )
                )
            continue

        # Execute yesterday's signal at today's open (T signal -> T+1 open fill).
        if pending_target is not None and pending_target != (1 if position > 0 else 0):
            side = "BUY" if pending_target == 1 else "SELL"
            reason, detail = _check_block(side, bar, prev_close, buy_date, rules)
            if reason:
                blocked.append(
                    SimulatedBlock(
                        reason=reason,
                        side=side,
                        signal_date=prev_date or bar.trade_date,
                        fill_date=bar.trade_date,
                        detail=detail,
                    )
                )
            else:
                trade = _execute_fill(
                    side=side,
                    bar=bar,
                    signal_date=prev_date or bar.trade_date,
                    cash=cash,
                    position=position,
                    avg_cost=avg_cost,
                    fees=fees,
                    slip=slip,
                    trades=trades,
                )
                cash, position, avg_cost, buy_date = trade
        prev_date = bar.trade_date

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
        prev_close = bar.close

    metrics = _compute_metrics(
        equity_curve, trades, initial_cash, skipped=pre_filtered + skipped, blocked=blocked
    )

    benchmark = None
    if benchmark_bars is not None and benchmark_security_id is not None:
        benchmark = _compute_benchmark(benchmark_security_id, benchmark_bars, initial_cash, fees)
        benchmark.excess_return_pct = round(
            metrics.total_return_pct - benchmark.total_return_pct, 2
        )

    split_config: dict[str, Any] = {}
    in_sample_metrics: BacktestMetrics | None = None
    oos_metrics: BacktestMetrics | None = None
    if split_date is not None or in_sample_ratio is not None:
        if split_date is None and in_sample_ratio is not None and equity_curve:
            idx = max(1, min(len(equity_curve) - 1, int(len(equity_curve) * in_sample_ratio)))
            split_date = date.fromisoformat(equity_curve[idx]["date"])
        split_config = {
            "split_date": split_date.isoformat() if split_date else None,
            "in_sample_ratio": in_sample_ratio,
        }
        is_curve = [p for p in equity_curve if split_date and p["date"] < split_date.isoformat()]
        oos_curve = [p for p in equity_curve if split_date and p["date"] >= split_date.isoformat()]
        is_trades = [t for t in trades if split_date and t.fill_date < split_date]
        oos_trades = [t for t in trades if split_date and t.fill_date >= split_date]
        oos_start_cash = is_curve[-1]["equity"] if is_curve else float(initial_cash)
        in_sample_metrics = _compute_metrics(is_curve, is_trades, initial_cash)
        oos_metrics = _compute_metrics(oos_curve, oos_trades, oos_start_cash)

    return BacktestResult(
        strategy=strategy,
        params=validated,
        metrics=metrics,
        equity_curve=equity_curve,
        trades=trades,
        data_source=data_source,
        fee_rate=fee_rate,
        slippage_bps=slippage_bps,
        market_rules=rules,
        fee_model=fees,
        benchmark=benchmark,
        split_config=split_config,
        in_sample_metrics=in_sample_metrics,
        oos_metrics=oos_metrics,
        blocked_signals=blocked,
    )
