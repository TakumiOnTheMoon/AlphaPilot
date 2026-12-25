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

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from enum import StrEnum
from typing import Any

from app.domain.market_rules import detect_st, infer_board_limits
from app.domain.quality import is_point_in_time_available

TRADING_DAYS_PER_YEAR = 252
LOT_SIZE = 100
SIGNAL_DISCLOSURE_TIME = time(9, 0)  # 17:00 Asia/Shanghai == 09:00 UTC
DEFAULT_RISK_FREE_RATE = 0.02
MIN_PORTFOLIO_SECURITIES = 2
MAX_PORTFOLIO_SECURITIES = 10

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
    "is_st": False,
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
    BOLLINGER_REVERSION = "bollinger_reversion"
    TURTLE_BREAKOUT = "turtle_breakout"
    RSI_REVERSION = "rsi_reversion"


class RebalanceFreq(StrEnum):
    """Portfolio rebalance frequency (Phase R-2; ``none`` keeps legacy behavior)."""

    NONE = "none"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"


class GridSortBy(StrEnum):
    """Whitelisted IN-SAMPLE ranking keys for parameter grids (never OOS)."""

    IN_SAMPLE_TOTAL_RETURN = "in_sample_total_return"
    IN_SAMPLE_SHARPE = "in_sample_sharpe"
    IN_SAMPLE_CALMAR = "in_sample_calmar"


STRATEGY_SCHEMAS: dict[str, dict[str, Any]] = {
    StrategyName.MA_CROSS.value: {
        "label": "双均线交叉",
        "description": "双均线交叉：快线上穿慢线满仓，下穿清仓（T 日收盘信号，T+1 开盘成交）。",
        "parameters": {
            "fast_window": {"type": "integer", "minimum": 2, "maximum": 60, "default": 5},
            "slow_window": {"type": "integer", "minimum": 3, "maximum": 200, "default": 20},
        },
    },
    StrategyName.MOMENTUM.value: {
        "label": "N 日动量突破",
        "description": "N 日动量突破：过去 N 日涨幅达到阈值满仓，否则清仓（T+1 开盘成交）。",
        "parameters": {
            "lookback_window": {"type": "integer", "minimum": 2, "maximum": 120, "default": 10},
            "threshold_pct": {"type": "number", "minimum": 0.1, "maximum": 100, "default": 2.0},
        },
    },
    StrategyName.BOLLINGER_REVERSION.value: {
        "label": "布林带均值回归",
        "description": (
            "布林带均值回归：收盘跌破下轨买入，回升突破中轨卖出（T 日收盘信号，T+1 开盘成交）。"
        ),
        "parameters": {
            "window": {"type": "integer", "minimum": 5, "maximum": 120, "default": 20},
            "num_std": {"type": "number", "minimum": 0.5, "maximum": 5.0, "default": 2.0},
        },
    },
    StrategyName.TURTLE_BREAKOUT.value: {
        "label": "海龟唐奇安通道突破",
        "description": (
            "海龟唐奇安通道突破：收盘突破前 N 日最高价买入，跌破前 M 日最低价卖出（T+1 开盘成交）。"
        ),
        "parameters": {
            "entry_window": {"type": "integer", "minimum": 5, "maximum": 120, "default": 20},
            "exit_window": {"type": "integer", "minimum": 2, "maximum": 120, "default": 10},
        },
    },
    StrategyName.RSI_REVERSION.value: {
        "label": "RSI 超买超卖",
        "description": (
            "RSI 超买超卖：RSI 下穿超卖阈值后拐头买入，上穿超买阈值卖出（T+1 开盘成交）。"
        ),
        "parameters": {
            "rsi_window": {"type": "integer", "minimum": 2, "maximum": 60, "default": 14},
            "oversold": {"type": "number", "minimum": 1, "maximum": 50, "default": 30.0},
            "overbought": {"type": "number", "minimum": 50, "maximum": 99, "default": 70.0},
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
    sharpe_ratio: float = 0.0
    calmar_ratio: float = 0.0
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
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
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    # Phase Y: execution model + auditable fill log / position stats (stateful_event only).
    execution_model: str = "stateless_target_weight"
    execution_stats: Any = None
    simulated_fills: list[Any] = field(default_factory=list)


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
    if (
        strategy == StrategyName.TURTLE_BREAKOUT.value
        and result["exit_window"] >= result["entry_window"]
    ):
        raise ValueError("exit_window 必须小于 entry_window")
    if strategy == StrategyName.RSI_REVERSION.value and result["oversold"] >= result["overbought"]:
        raise ValueError("oversold 必须小于 overbought")
    return result


def validate_market_rules(
    rules: dict[str, Any] | None,
    *,
    code: str | None = None,
    exchange: str | None = None,
    security_type: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """Validate/merge market rules and auto-detect board/ST price limits when not explicit.

    ST / *ST detection uses the security `name` (or an explicit `is_st` rule flag).
    """
    explicit = rules or {}
    merged = {**DEFAULT_MARKET_RULES, **explicit}
    unknown = set(merged) - set(DEFAULT_MARKET_RULES)
    if unknown:
        raise ValueError(f"不支持的 A 股规则字段: {', '.join(sorted(unknown))}")
    for key in ("enable_t_plus_one", "enable_price_limits", "skip_suspended", "is_st"):
        if not isinstance(merged[key], bool):
            raise ValueError(f"{key} 必须是布尔值")
    for key in ("limit_up_pct", "limit_down_pct"):
        v = merged[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not (0 < v <= 100):
            raise ValueError(f"{key} 必须在 (0, 100] 之间")

    is_st = bool(explicit.get("is_st", False)) or detect_st(name)
    board = infer_board_limits(
        code,
        exchange=exchange,
        security_type=security_type,
        name=("ST" if is_st else None),
        default_limit_pct=float(DEFAULT_MARKET_RULES["limit_up_pct"]),
    )
    # Explicit request limits always win; otherwise infer from the board type (+ ST).
    if "limit_up_pct" not in explicit:
        merged["limit_up_pct"] = board.limit_up_pct
    if "limit_down_pct" not in explicit:
        merged["limit_down_pct"] = board.limit_down_pct
    merged["is_st"] = is_st
    merged["board_type"] = board.board_type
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


def _rsi_series(closes: Sequence[float], period: int) -> list[float] | None:
    """Simple average-gain/loss RSI series (Wilder's smoothing); None if not enough data."""
    if period < 1 or len(closes) < period + 1:
        return None
    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))
    # Wilder smoothing seeded with the first `period` simple averages.
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    def _rsi(g: float, l: float) -> float:  # noqa: E741
        if l == 0.0:
            return 100.0 if g > 0 else 50.0
        rs = g / l
        return 100.0 - (100.0 / (1.0 + rs))

    values = [_rsi(avg_gain, avg_loss)]
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        values.append(_rsi(avg_gain, avg_loss))
    return values


def _bollinger_bands(
    window_closes: Sequence[float], window: int, num_std: float
) -> tuple[float, float, float] | None:
    """Return (mid, upper, lower) for the trailing `window` closes, or None if insufficient."""
    if window < 1 or len(window_closes) < window:
        return None
    sample = list(window_closes[-window:])
    mid = sum(sample) / window
    variance = sum((c - mid) ** 2 for c in sample) / window
    std = math.sqrt(variance)
    return mid, mid + num_std * std, mid - num_std * std


def generate_signal(
    strategy: str,
    params: dict[str, Any],
    visible_closes: list[float],
    visible_highs: list[float] | None = None,
    visible_lows: list[float] | None = None,
) -> int:
    """Return target exposure (1=long, 0=flat) using ONLY visible (point-in-time) bars.

    ``visible_highs`` / ``visible_lows`` are optional and default to the visible closes so
    close-only strategies (and legacy callers) keep working unchanged.
    """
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
    if strategy == StrategyName.BOLLINGER_REVERSION.value:
        window = int(params["window"])
        num_std = float(params["num_std"])
        bands = _bollinger_bands(visible_closes, window, num_std)
        if bands is None:
            return 0
        _mid, _upper, lower = bands
        close = visible_closes[-1]
        # Mean reversion: long while the close is dislocated below the lower band; exit once the
        # close recovers back to/above the band (stateless target exposure).
        return 1 if close < lower else 0
    if strategy == StrategyName.TURTLE_BREAKOUT.value:
        entry = int(params["entry_window"])
        exit_window = int(params["exit_window"])
        highs = visible_highs if visible_highs is not None else visible_closes
        lows = visible_lows if visible_lows is not None else visible_closes
        n = len(visible_closes)
        if n < entry + 1 or len(highs) < entry + 1 or len(lows) < exit_window + 1:
            return 0
        close = visible_closes[-1]
        # Exit: close breaks below the prior M-day Donchian low -> flat.
        prior_low = min(lows[-exit_window - 1 : -1])
        if close < prior_low:
            return 0
        # Entry: a close broke above the prior N-day high within the last `exit_window` bars.
        # Scanning the visible history keeps the signal stateless (no carried position state).
        lookback = min(exit_window, n - entry)
        for j in range(n - lookback, n + 1):
            if j < entry + 1:
                continue
            prior_high = max(highs[j - entry - 1 : j - 1])
            if visible_closes[j - 1] > prior_high:
                return 1
        return 0
    if strategy == StrategyName.RSI_REVERSION.value:
        period = int(params["rsi_window"])
        oversold = float(params["oversold"])
        overbought = float(params["overbought"])
        series = _rsi_series(visible_closes, period)
        if series is None:
            return 0
        current = series[-1]
        # Exit: RSI pushes up to/above the overbought threshold -> flat.
        if current >= overbought:
            return 0
        # Entry/hold: long while the oversold zone was hit and RSI has not yet reached overbought.
        if current <= oversold:
            return 1
        # Scan back: if RSI dipped into oversold recently and hasn't reached overbought, stay long.
        for value in reversed(series[:-1]):
            if value <= oversold:
                return 1
            if value >= overbought:
                return 0
        return 0
    raise ValueError(f"不支持的策略: {strategy}")


def compute_sharpe_ratio(
    equity_values: Sequence[float],
    *,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
) -> float:
    """Annualized Sharpe ratio from daily simple returns (sample stdev, 252 days)."""
    if risk_free_rate < 0:
        raise ValueError("risk_free_rate 不能为负")
    returns: list[float] = []
    for prev, cur in zip(equity_values, equity_values[1:], strict=False):
        if prev > 0:
            returns.append((cur - prev) / prev)
    if len(returns) < 2:
        return 0.0
    stdev = statistics.stdev(returns)
    if stdev <= 0:
        return 0.0
    daily_rf = risk_free_rate / TRADING_DAYS_PER_YEAR
    mean_excess = sum(r - daily_rf for r in returns) / len(returns)
    return round((mean_excess / stdev) * math.sqrt(TRADING_DAYS_PER_YEAR), 2)


def compute_calmar_ratio(annualized_return_pct: float, max_drawdown_pct: float) -> float:
    """Calmar ratio = annualized return / |max drawdown| (0 when no drawdown)."""
    if max_drawdown_pct <= 0:
        return 0.0
    return round(annualized_return_pct / abs(max_drawdown_pct), 2)


def _compute_metrics(
    equity_curve: list[dict[str, Any]],
    trades: list[SimulatedTrade],
    initial_cash: float,
    *,
    skipped: int = 0,
    blocked: list[SimulatedBlock] | None = None,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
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
    equity_values = [float(p["equity"]) for p in equity_curve]
    sharpe = compute_sharpe_ratio(equity_values, risk_free_rate=risk_free_rate)
    calmar = compute_calmar_ratio(annualized, max_dd)
    sells = [t for t in trades if t.side == "SELL"]
    wins = sum(1 for t in sells if (t.realized_pnl or 0) > 0)
    by_reason: dict[str, int] = {}
    for b in blocked or []:
        by_reason[b.reason] = by_reason.get(b.reason, 0) + 1
    return BacktestMetrics(
        total_return_pct=round(total_return, 2),
        annualized_return_pct=round(annualized, 2),
        max_drawdown_pct=round(max_dd, 2),
        sharpe_ratio=sharpe,
        calmar_ratio=calmar,
        risk_free_rate=risk_free_rate,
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
    security_id: int,
    bars: list[BacktestBar],
    initial_cash: float,
    fee_model: dict[str, Any],
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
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
    m = _compute_metrics(curve, [], initial_cash, risk_free_rate=risk_free_rate)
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
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    start: date | None = None,
    end: date | None = None,
    data_source: str = "mock",
    market_rules: dict[str, Any] | None = None,
    fee_model: dict[str, Any] | None = None,
    benchmark_bars: list[BacktestBar] | None = None,
    benchmark_security_id: int | None = None,
    split_date: date | None = None,
    in_sample_ratio: float | None = None,
    code: str | None = None,
    exchange: str | None = None,
    security_type: str | None = None,
    name: str | None = None,
) -> BacktestResult:
    """Replay deterministic bars with strict T-signal / T+1-open fill and A-share realism."""
    validated = validate_backtest_params(strategy, params or {})
    rules = validate_market_rules(
        market_rules, code=code, exchange=exchange, security_type=security_type, name=name
    )
    fees = validate_fee_model(fee_model, fee_rate=fee_rate, slippage_bps=slippage_bps)
    if initial_cash <= 0 or fee_rate < 0 or slippage_bps < 0:
        raise ValueError("initial_cash 必须 > 0，fee_rate/slippage_bps 不能为负")
    if not (0.0 <= risk_free_rate <= 1.0):
        raise ValueError("risk_free_rate 必须在 [0, 1] 之间")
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
    visible_highs: list[float] = []
    visible_lows: list[float] = []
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
        visible_highs.append(bar.high)
        visible_lows.append(bar.low)
        pending_target = generate_signal(
            strategy, validated, visible_closes, visible_highs, visible_lows
        )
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
        equity_curve,
        trades,
        initial_cash,
        skipped=pre_filtered + skipped,
        blocked=blocked,
        risk_free_rate=risk_free_rate,
    )

    benchmark = None
    if benchmark_bars is not None and benchmark_security_id is not None:
        benchmark = _compute_benchmark(
            benchmark_security_id,
            benchmark_bars,
            initial_cash,
            fees,
            risk_free_rate=risk_free_rate,
        )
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
        in_sample_metrics = _compute_metrics(
            is_curve, is_trades, initial_cash, risk_free_rate=risk_free_rate
        )
        oos_metrics = _compute_metrics(
            oos_curve, oos_trades, oos_start_cash, risk_free_rate=risk_free_rate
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
        market_rules=rules,
        fee_model=fees,
        benchmark=benchmark,
        split_config=split_config,
        in_sample_metrics=in_sample_metrics,
        oos_metrics=oos_metrics,
        blocked_signals=blocked,
        risk_free_rate=risk_free_rate,
    )


MAX_GRID_COMBINATIONS = 25
GRID_SORT_BY = GridSortBy.IN_SAMPLE_TOTAL_RETURN.value

DEFAULT_PARAM_GRIDS: dict[str, dict[str, list[Any]]] = {
    StrategyName.MA_CROSS.value: {
        "fast_window": [3, 5, 10],
        "slow_window": [15, 20, 30],
    },
    StrategyName.MOMENTUM.value: {
        "lookback_window": [5, 10, 20],
        "threshold_pct": [1.0, 2.0, 5.0],
    },
    StrategyName.BOLLINGER_REVERSION.value: {
        "window": [10, 20, 30],
        "num_std": [1.5, 2.0, 2.5],
    },
    StrategyName.TURTLE_BREAKOUT.value: {
        "entry_window": [10, 20, 30],
        "exit_window": [5, 10, 15],
    },
    StrategyName.RSI_REVERSION.value: {
        "rsi_window": [6, 14, 21],
        "oversold": [20.0, 30.0, 40.0],
        "overbought": [60.0, 70.0, 80.0],
    },
}


@dataclass
class GridCandidate:
    """One evaluated parameter combination (IS and OOS metrics computed independently)."""

    params: dict[str, Any]
    in_sample_metrics: BacktestMetrics
    oos_metrics: BacktestMetrics
    oos_degradation: float
    rank: int = 0
    result: BacktestResult | None = None


@dataclass
class GridSearchResult:
    strategy: str
    total_combinations: int
    evaluated: int
    skipped_invalid: int
    max_combinations: int
    sort_by: str
    split_config: dict[str, Any]
    market_rules: dict[str, Any]
    fee_model: dict[str, Any]
    rows: list[GridCandidate]
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    notice: str = SIMULATION_NOTICE


def run_parameter_grid(
    bars: list[BacktestBar],
    *,
    strategy: str,
    param_grid: dict[str, list[Any]] | None = None,
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0003,
    slippage_bps: float = 5.0,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    start: date | None = None,
    end: date | None = None,
    data_source: str = "mock",
    market_rules: dict[str, Any] | None = None,
    fee_model: dict[str, Any] | None = None,
    split_date: date | None = None,
    in_sample_ratio: float | None = None,
    code: str | None = None,
    exchange: str | None = None,
    security_type: str | None = None,
    name: str | None = None,
    max_combinations: int = MAX_GRID_COMBINATIONS,
    collect_results: bool = False,
    sort_by: str = GRID_SORT_BY,
) -> GridSearchResult:
    """Deterministic parameter grid scan ranked ONLY by in-sample metrics (Phase J/L).

    Anti-overfitting: candidates are ranked strictly by an IN-SAMPLE whitelist key
    (`in_sample_total_return` / `in_sample_sharpe` / `in_sample_calmar`) — never by
    out-of-sample metrics. Each row also reports
    `oos_degradation = IS total_return_pct - OOS total_return_pct`. A split
    (`split_date` or `in_sample_ratio`) is mandatory.
    """
    from itertools import product

    if strategy not in STRATEGY_SCHEMAS:
        raise ValueError(f"不支持的策略: {strategy}")
    if sort_by not in {v.value for v in GridSortBy}:
        raise ValueError(
            f"不支持的 sort_by: {sort_by}（仅允许 {', '.join(v.value for v in GridSortBy)}）"
        )
    if not (0.0 <= risk_free_rate <= 1.0):
        raise ValueError("risk_free_rate 必须在 [0, 1] 之间")
    if split_date is None and in_sample_ratio is None:
        raise ValueError("参数网格扫描必须传入 split_date 或 in_sample_ratio")
    if split_date is not None and in_sample_ratio is not None:
        raise ValueError("split_date 与 in_sample_ratio 不能同时指定")
    if in_sample_ratio is not None and not (0 < in_sample_ratio < 1):
        raise ValueError("in_sample_ratio 必须在 (0, 1) 之间")
    if max_combinations <= 0:
        raise ValueError("max_combinations 必须大于 0")

    schema_keys = set(STRATEGY_SCHEMAS[strategy]["parameters"])
    grid = dict(DEFAULT_PARAM_GRIDS[strategy]) if param_grid is None else dict(param_grid)
    if not grid:
        raise ValueError("参数网格不能为空")
    unknown = set(grid) - schema_keys
    if unknown:
        raise ValueError(f"策略 {strategy} 不支持网格参数: {', '.join(sorted(unknown))}")
    for key, values in grid.items():
        if not isinstance(values, (list, tuple)) or len(values) == 0:
            raise ValueError(f"网格参数 {key} 必须是非空列表")
        if len(values) > MAX_GRID_COMBINATIONS:
            raise ValueError(f"网格参数 {key} 取值过多（上限 {MAX_GRID_COMBINATIONS}）")
    for key in schema_keys:
        grid.setdefault(key, [STRATEGY_SCHEMAS[strategy]["parameters"][key]["default"]])

    keys = sorted(schema_keys)
    total = 1
    for key in keys:
        total *= len(grid[key])
    if total > max_combinations:
        raise ValueError(f"参数组合 {total} 超过上限 {max_combinations}，请缩小候选网格")

    rows: list[GridCandidate] = []
    skipped_invalid = 0
    first_result: BacktestResult | None = None
    for combo in product(*(grid[k] for k in keys)):
        params = dict(zip(keys, combo, strict=True))
        try:
            validate_backtest_params(strategy, params)
        except ValueError:
            skipped_invalid += 1
            continue
        res = run_backtest(
            bars,
            strategy=strategy,
            params=params,
            initial_cash=initial_cash,
            fee_rate=fee_rate,
            slippage_bps=slippage_bps,
            risk_free_rate=risk_free_rate,
            start=start,
            end=end,
            data_source=data_source,
            market_rules=market_rules,
            fee_model=fee_model,
            split_date=split_date,
            in_sample_ratio=in_sample_ratio,
            code=code,
            exchange=exchange,
            security_type=security_type,
            name=name,
        )
        if res.in_sample_metrics is None or res.oos_metrics is None:  # pragma: no cover
            raise ValueError("切分配置未产生 IS/OOS 指标")
        if first_result is None:
            first_result = res
        rows.append(
            GridCandidate(
                params=res.params,
                in_sample_metrics=res.in_sample_metrics,
                oos_metrics=res.oos_metrics,
                oos_degradation=round(
                    res.in_sample_metrics.total_return_pct - res.oos_metrics.total_return_pct, 2
                ),
                result=res if collect_results else None,
            )
        )

    if not rows:
        raise ValueError("没有有效的参数组合（全部被过滤）")

    # Anti-overfitting: rank strictly by IN-SAMPLE metrics (never OOS).
    def _params_key(row: GridCandidate) -> tuple[tuple[str, float], ...]:
        return tuple(sorted((k, float(v)) for k, v in row.params.items()))

    def _sort_key(row: GridCandidate) -> tuple[Any, ...]:
        m = row.in_sample_metrics
        if sort_by == GridSortBy.IN_SAMPLE_SHARPE.value:
            return (
                -m.sharpe_ratio,
                -m.total_return_pct,
                -m.annualized_return_pct,
                _params_key(row),
            )
        if sort_by == GridSortBy.IN_SAMPLE_CALMAR.value:
            return (
                -m.calmar_ratio,
                -m.total_return_pct,
                -m.annualized_return_pct,
                _params_key(row),
            )
        return (-m.total_return_pct, -m.annualized_return_pct, -m.sharpe_ratio, _params_key(row))

    rows.sort(key=_sort_key)
    for idx, row in enumerate(rows, start=1):
        row.rank = idx

    assert first_result is not None
    return GridSearchResult(
        strategy=strategy,
        total_combinations=total,
        evaluated=len(rows),
        skipped_invalid=skipped_invalid,
        max_combinations=max_combinations,
        sort_by=sort_by,
        split_config=first_result.split_config,
        market_rules=first_result.market_rules,
        fee_model=first_result.fee_model,
        rows=rows,
        risk_free_rate=risk_free_rate,
    )


@dataclass
class PortfolioSymbolResult:
    """Per-security contribution inside a multi-security equal-weight backtest (Phase N)."""

    security_id: int
    code: str | None
    name: str | None
    weight_pct: float
    allocation: float
    final_equity: float
    total_return_pct: float
    contribution_pct: float
    trade_count: int
    win_rate_pct: float
    max_drawdown_pct: float
    board_type: str = "UNKNOWN"
    limit_up_pct: float = 10.0


@dataclass
class PortfolioBacktestResult:
    """Equal-weight (default) multi-security deterministic backtest result (Phase N)."""

    strategy: str
    params: dict[str, Any]
    symbols: list[PortfolioSymbolResult]
    metrics: BacktestMetrics
    equity_curve: list[dict[str, Any]]
    benchmark: BenchmarkComparison | None = None
    data_source: str = "mock"
    fee_model: dict[str, Any] = field(default_factory=dict)
    notice: str = SIMULATION_NOTICE
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    rebalance_freq: str = RebalanceFreq.NONE.value


def run_portfolio_backtest(
    bars_by_security: dict[int, list[BacktestBar]],
    *,
    strategy: str,
    params: dict[str, Any] | None = None,
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0003,
    slippage_bps: float = 5.0,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE,
    start: date | None = None,
    end: date | None = None,
    data_source: str = "mock",
    market_rules: dict[str, Any] | None = None,
    fee_model: dict[str, Any] | None = None,
    benchmark_bars: list[BacktestBar] | None = None,
    benchmark_security_id: int | None = None,
    meta_by_security: dict[int, dict[str, str | None]] | None = None,
    weights: dict[int, float] | None = None,
    rebalance_freq: str = RebalanceFreq.NONE.value,
) -> PortfolioBacktestResult:
    """Run a multi-security (2~10) portfolio backtest with equal weights by default.

    Each security is simulated independently with its own cash allocation using the same
    deterministic A-share rules (T+1, price limits incl. ST, suspension skip, full fee
    model) and point-in-time bars. The combined equity curve is the daily sum across
    securities (forward-filled when a symbol has no bar on a date).
    """
    security_ids = list(bars_by_security)
    if not (MIN_PORTFOLIO_SECURITIES <= len(security_ids) <= MAX_PORTFOLIO_SECURITIES):
        raise ValueError(
            f"组合回测标的数量必须在 {MIN_PORTFOLIO_SECURITIES}~{MAX_PORTFOLIO_SECURITIES} 之间"
        )
    if initial_cash <= 0:
        raise ValueError("initial_cash 必须 > 0")
    if weights is None:
        raw_weights = dict.fromkeys(security_ids, 1.0)
    else:
        unknown = set(weights) - set(security_ids)
        if unknown:
            raise ValueError(f"权重包含未知标的: {sorted(unknown)}")
        raw_weights = {sid: float(weights.get(sid, 0.0)) for sid in security_ids}
    if any(w <= 0 for w in raw_weights.values()):
        raise ValueError("权重必须全部大于 0")
    total_weight = sum(raw_weights.values())
    if total_weight <= 0:
        raise ValueError("权重合计必须大于 0")

    meta = meta_by_security or {}
    fees = validate_fee_model(fee_model, fee_rate=fee_rate, slippage_bps=slippage_bps)
    allocations = {
        sid: round(initial_cash * (raw_weights[sid] / total_weight), 2) for sid in security_ids
    }
    try:
        rebalance = RebalanceFreq(rebalance_freq)
    except ValueError as exc:
        raise ValueError("rebalance_freq 必须为 none / monthly / quarterly") from exc
    validated_params = validate_backtest_params(strategy, params or {})
    if rebalance != RebalanceFreq.NONE:
        return _run_rebalanced_portfolio(
            bars_by_security=bars_by_security,
            security_ids=security_ids,
            strategy=strategy,
            params=validated_params,
            raw_weights=raw_weights,
            total_weight=total_weight,
            initial_cash=initial_cash,
            risk_free_rate=risk_free_rate,
            start=start,
            end=end,
            data_source=data_source,
            market_rules=market_rules,
            fees=fees,
            benchmark_bars=benchmark_bars,
            benchmark_security_id=benchmark_security_id,
            meta=meta,
            allocations=allocations,
            rebalance_freq=rebalance,
        )

    sub_results: list[tuple[int, float, BacktestResult]] = []
    for sid in security_ids:
        weight = raw_weights[sid] / total_weight
        info = meta.get(sid, {})
        res = run_backtest(
            bars_by_security[sid],
            strategy=strategy,
            params=validated_params,
            initial_cash=allocations[sid],
            fee_rate=fee_rate,
            slippage_bps=slippage_bps,
            risk_free_rate=risk_free_rate,
            start=start,
            end=end,
            data_source=data_source,
            market_rules=market_rules,
            fee_model=fee_model,
            code=info.get("code"),
            exchange=info.get("exchange"),
            security_type=info.get("security_type"),
            name=info.get("name"),
        )
        sub_results.append((sid, weight, res))

    # Combined equity curve over the union of dates (forward-fill missing bars).
    all_dates: set[str] = set()
    curves_by_sid: dict[int, dict[str, float]] = {}
    for sid, _, res in sub_results:
        curves_by_sid[sid] = {p["date"]: float(p["equity"]) for p in res.equity_curve}
        all_dates.update(curves_by_sid[sid])
    last_value: dict[int, float] = {sid: allocations[sid] for sid in security_ids}
    combined_curve: list[dict[str, Any]] = []
    for day in sorted(all_dates):
        total = 0.0
        for sid in security_ids:
            value = curves_by_sid[sid].get(day)
            if value is not None:
                last_value[sid] = value
            total += last_value[sid]
        combined_curve.append({"date": day, "equity": round(total, 2)})

    all_trades: list[SimulatedTrade] = []
    all_blocked: list[SimulatedBlock] = []
    skipped = 0
    for _, _, res in sub_results:
        all_trades.extend(res.trades)
        all_blocked.extend(res.blocked_signals)
        skipped += res.metrics.skipped_quality_bars
    metrics = _compute_metrics(
        combined_curve,
        all_trades,
        initial_cash,
        skipped=skipped,
        blocked=all_blocked,
        risk_free_rate=risk_free_rate,
    )

    symbols: list[PortfolioSymbolResult] = []
    for sid, weight, res in sub_results:
        alloc = allocations[sid]
        info = meta.get(sid, {})
        contribution = (res.metrics.final_cash - alloc) / initial_cash * 100
        symbols.append(
            PortfolioSymbolResult(
                security_id=sid,
                code=info.get("code"),
                name=info.get("name"),
                weight_pct=round(weight * 100, 2),
                allocation=alloc,
                final_equity=res.metrics.final_cash,
                total_return_pct=res.metrics.total_return_pct,
                contribution_pct=round(contribution, 2),
                trade_count=res.metrics.trade_count,
                win_rate_pct=res.metrics.win_rate_pct,
                max_drawdown_pct=res.metrics.max_drawdown_pct,
                board_type=str(res.market_rules.get("board_type", "UNKNOWN")),
                limit_up_pct=float(res.market_rules.get("limit_up_pct", 10.0)),
            )
        )

    benchmark: BenchmarkComparison | None = None
    if benchmark_bars is not None and benchmark_security_id is not None:
        benchmark = _compute_benchmark(
            benchmark_security_id,
            benchmark_bars,
            initial_cash,
            fees,
            risk_free_rate=risk_free_rate,
        )
        benchmark.excess_return_pct = round(
            metrics.total_return_pct - benchmark.total_return_pct, 2
        )

    return PortfolioBacktestResult(
        strategy=strategy,
        params=sub_results[0][2].params,
        symbols=symbols,
        metrics=metrics,
        equity_curve=combined_curve,
        benchmark=benchmark,
        data_source=data_source,
        fee_model=fees,
        risk_free_rate=risk_free_rate,
        rebalance_freq=rebalance.value,
    )


def _period_key(day: date, freq: RebalanceFreq) -> tuple[int, int]:
    if freq == RebalanceFreq.QUARTERLY:
        return (day.year, (day.month - 1) // 3)
    return (day.year, day.month)


def _rebalance_schedule(dates: Sequence[date], freq: RebalanceFreq) -> dict[date, date]:
    """Map each period-end signal date to its next trading date (T close -> T+1 open)."""
    ordered = sorted(set(dates))
    schedule: dict[date, date] = {}
    for prev_day, next_day in zip(ordered, ordered[1:], strict=False):
        if _period_key(prev_day, freq) != _period_key(next_day, freq):
            schedule[prev_day] = next_day
    return schedule


def _rebalance_sell(
    *,
    day: date,
    signal_date: date,
    bar: BacktestBar,
    quantity: int,
    sid: int,
    fees: dict[str, Any],
    slip: float,
    cash: float,
    positions: dict[int, int],
    avg_cost: dict[int, float],
    last_buy_date: dict[int, date | None],
    realized_pnl: dict[int, float],
    trades_by_sid: dict[int, list[SimulatedTrade]],
    all_trades: list[SimulatedTrade],
) -> float:
    fill_price = bar.open * (1 - slip)
    gross = quantity * fill_price
    commission = max(gross * fees["commission_rate"], fees["min_commission"])
    stamp_tax = gross * fees["stamp_tax_rate"]
    transfer_fee = gross * fees["transfer_fee_rate"]
    total_fee = commission + stamp_tax + transfer_fee
    cash += gross - total_fee
    realized = (gross - total_fee) - avg_cost[sid] * quantity
    realized_pnl[sid] += realized
    positions[sid] -= quantity
    if positions[sid] <= 0:
        positions[sid] = 0
        avg_cost[sid] = 0.0
        last_buy_date[sid] = None
    trade = SimulatedTrade(
        side="SELL",
        signal_date=signal_date,
        fill_date=day,
        fill_price=round(fill_price, 4),
        quantity=quantity,
        gross=round(gross, 2),
        fee=round(total_fee, 2),
        slippage_cost=round(quantity * bar.open * slip, 2),
        cash_after=round(cash, 2),
        realized_pnl=round(realized, 2),
        commission=round(commission, 2),
        stamp_tax=round(stamp_tax, 2),
        transfer_fee=round(transfer_fee, 2),
    )
    trades_by_sid[sid].append(trade)
    all_trades.append(trade)
    return cash


def _rebalance_buy(
    *,
    day: date,
    signal_date: date,
    bar: BacktestBar,
    desired_quantity: int,
    sid: int,
    fees: dict[str, Any],
    slip: float,
    cash: float,
    positions: dict[int, int],
    avg_cost: dict[int, float],
    last_buy_date: dict[int, date | None],
    trades_by_sid: dict[int, list[SimulatedTrade]],
    all_trades: list[SimulatedTrade],
) -> float:
    fill_price = bar.open * (1 + slip)
    max_affordable = (
        int(
            max(0.0, cash)
            / (fill_price * (1 + fees["commission_rate"] + fees["transfer_fee_rate"]))
            // LOT_SIZE
        )
        * LOT_SIZE
    )
    quantity = min(desired_quantity, max_affordable)
    while quantity > 0:
        gross = quantity * fill_price
        commission = max(gross * fees["commission_rate"], fees["min_commission"])
        transfer_fee = gross * fees["transfer_fee_rate"]
        if gross + commission + transfer_fee <= cash + 1e-9:
            break
        quantity -= LOT_SIZE
    if quantity <= 0:
        return cash
    gross = quantity * fill_price
    commission = max(gross * fees["commission_rate"], fees["min_commission"])
    transfer_fee = gross * fees["transfer_fee_rate"]
    total_fee = commission + transfer_fee
    cash -= gross + total_fee
    old_qty = positions[sid]
    old_cost = avg_cost[sid] * old_qty
    new_qty = old_qty + quantity
    positions[sid] = new_qty
    avg_cost[sid] = (old_cost + gross + total_fee) / new_qty
    last_buy_date[sid] = day
    trade = SimulatedTrade(
        side="BUY",
        signal_date=signal_date,
        fill_date=day,
        fill_price=round(fill_price, 4),
        quantity=quantity,
        gross=round(gross, 2),
        fee=round(total_fee, 2),
        slippage_cost=round(quantity * bar.open * slip, 2),
        cash_after=round(cash, 2),
        realized_pnl=None,
        commission=round(commission, 2),
        stamp_tax=0.0,
        transfer_fee=round(transfer_fee, 2),
    )
    trades_by_sid[sid].append(trade)
    all_trades.append(trade)
    return cash


def _apply_rebalance_orders(
    *,
    day: date,
    signal_date: date,
    bars_today: dict[int, BacktestBar],
    target_weights: dict[int, float],
    security_ids: list[int],
    cash: float,
    positions: dict[int, int],
    avg_cost: dict[int, float],
    last_buy_date: dict[int, date | None],
    prev_close: dict[int, float | None],
    last_close: dict[int, float | None],
    realized_pnl: dict[int, float],
    trades_by_sid: dict[int, list[SimulatedTrade]],
    all_trades: list[SimulatedTrade],
    blocked: list[SimulatedBlock],
    fees: dict[str, Any],
    slip: float,
    rules_by_sid: dict[int, dict[str, Any]],
) -> float:
    """Execute one rebalance day: sells first, then buys, respecting A-share rules/cash."""
    equity_open = cash
    for sid in security_ids:
        bar = bars_today.get(sid)
        px = bar.open if bar is not None and bar.open > 0 else (last_close.get(sid) or 0.0)
        equity_open += positions[sid] * px

    tradable: dict[int, BacktestBar] = {}
    target_qty: dict[int, int] = {}
    for sid in security_ids:
        bar = bars_today.get(sid)
        rules = rules_by_sid[sid]
        suspended = bar is None or bar.open <= 0 or (rules["skip_suspended"] and bar.volume <= 0)
        desired_weight = max(0.0, float(target_weights.get(sid, 0.0)))
        if suspended:
            holding = positions[sid] > 0
            if holding or desired_weight > 0:
                blocked.append(
                    SimulatedBlock(
                        reason="SUSPENDED_SKIPPED",
                        side="SELL" if holding and desired_weight <= 0 else "BUY",
                        signal_date=signal_date,
                        fill_date=day,
                        detail=(
                            "当日无可用行情，跳过再平衡撮合"
                            if bar is None
                            else f"volume={bar.volume} 无成交，跳过再平衡撮合"
                        ),
                    )
                )
            target_qty[sid] = positions[sid]
            continue
        assert bar is not None
        tradable[sid] = bar
        if desired_weight <= 0:
            target_qty[sid] = 0
        else:
            fill_price = bar.open * (1 + slip)
            lots = int((equity_open * desired_weight) / fill_price // LOT_SIZE)
            target_qty[sid] = max(0, lots) * LOT_SIZE

    for sid in security_ids:
        bar = tradable.get(sid)
        if bar is None:
            continue
        delta = positions[sid] - target_qty[sid]
        if delta <= 0:
            continue
        reason, detail = _check_block(
            "SELL", bar, prev_close.get(sid), last_buy_date.get(sid), rules_by_sid[sid]
        )
        if reason:
            blocked.append(
                SimulatedBlock(
                    reason=reason,
                    side="SELL",
                    signal_date=signal_date,
                    fill_date=day,
                    detail=detail,
                )
            )
            continue
        quantity = (delta // LOT_SIZE) * LOT_SIZE
        if quantity > 0:
            cash = _rebalance_sell(
                day=day,
                signal_date=signal_date,
                bar=bar,
                quantity=quantity,
                sid=sid,
                fees=fees,
                slip=slip,
                cash=cash,
                positions=positions,
                avg_cost=avg_cost,
                last_buy_date=last_buy_date,
                realized_pnl=realized_pnl,
                trades_by_sid=trades_by_sid,
                all_trades=all_trades,
            )

    for sid in security_ids:
        bar = tradable.get(sid)
        if bar is None:
            continue
        delta = target_qty[sid] - positions[sid]
        if delta <= 0:
            continue
        reason, detail = _check_block(
            "BUY", bar, prev_close.get(sid), last_buy_date.get(sid), rules_by_sid[sid]
        )
        if reason:
            blocked.append(
                SimulatedBlock(
                    reason=reason,
                    side="BUY",
                    signal_date=signal_date,
                    fill_date=day,
                    detail=detail,
                )
            )
            continue
        desired = (delta // LOT_SIZE) * LOT_SIZE
        before = len(trades_by_sid[sid])
        cash = _rebalance_buy(
            day=day,
            signal_date=signal_date,
            bar=bar,
            desired_quantity=desired,
            sid=sid,
            fees=fees,
            slip=slip,
            cash=cash,
            positions=positions,
            avg_cost=avg_cost,
            last_buy_date=last_buy_date,
            trades_by_sid=trades_by_sid,
            all_trades=all_trades,
        )
        if len(trades_by_sid[sid]) == before:
            blocked.append(
                SimulatedBlock(
                    reason="INSUFFICIENT_CASH",
                    side="BUY",
                    signal_date=signal_date,
                    fill_date=day,
                    detail="现金不足以买入最小一手，跳过再平衡买入",
                )
            )
    return cash


def _run_rebalanced_portfolio(
    *,
    bars_by_security: dict[int, list[BacktestBar]],
    security_ids: list[int],
    strategy: str,
    params: dict[str, Any],
    raw_weights: dict[int, float],
    total_weight: float,
    initial_cash: float,
    risk_free_rate: float,
    start: date | None,
    end: date | None,
    data_source: str,
    market_rules: dict[str, Any] | None,
    fees: dict[str, Any],
    benchmark_bars: list[BacktestBar] | None,
    benchmark_security_id: int | None,
    meta: dict[int, dict[str, str | None]],
    allocations: dict[int, float],
    rebalance_freq: RebalanceFreq,
) -> PortfolioBacktestResult:
    """Unified portfolio simulation with period-end equal-weight rebalancing.

    On each period-end close the strategy signal decides active symbols; active symbols
    receive equal target weights and orders are filled at the next trading day's open
    under A-share rules (T+1, price limits, suspension skip, full fee model).
    """
    trusted_by_sid = {
        sid: _trusted_bars(bars_by_security[sid], start=start, end=end) for sid in security_ids
    }
    pre_filtered = 0
    for sid in security_ids:
        in_range = [
            b
            for b in bars_by_security[sid]
            if (start is None or b.trade_date >= start) and (end is None or b.trade_date <= end)
        ]
        pre_filtered += max(0, len(in_range) - len(trusted_by_sid[sid]))
    bars_by_sid_date = {
        sid: {bar.trade_date: bar for bar in trusted_by_sid[sid]} for sid in security_ids
    }
    all_dates = sorted({bar.trade_date for sid in security_ids for bar in trusted_by_sid[sid]})
    schedule = _rebalance_schedule(all_dates, rebalance_freq)
    normalized_weights = {sid: raw_weights[sid] / total_weight for sid in security_ids}
    rules_by_sid = {
        sid: validate_market_rules(
            market_rules,
            code=meta.get(sid, {}).get("code"),
            exchange=meta.get(sid, {}).get("exchange"),
            security_type=meta.get(sid, {}).get("security_type"),
            name=meta.get(sid, {}).get("name"),
        )
        for sid in security_ids
    }
    slip = fees["slippage_bps"] / 10000.0

    cash = float(initial_cash)
    positions: dict[int, int] = dict.fromkeys(security_ids, 0)
    avg_cost: dict[int, float] = dict.fromkeys(security_ids, 0.0)
    last_buy_date: dict[int, date | None] = dict.fromkeys(security_ids)
    last_close: dict[int, float | None] = dict.fromkeys(security_ids)
    visible_closes: dict[int, list[float]] = {sid: [] for sid in security_ids}
    visible_highs: dict[int, list[float]] = {sid: [] for sid in security_ids}
    visible_lows: dict[int, list[float]] = {sid: [] for sid in security_ids}
    realized_pnl: dict[int, float] = dict.fromkeys(security_ids, 0.0)
    trades_by_sid: dict[int, list[SimulatedTrade]] = {sid: [] for sid in security_ids}
    per_symbol_curves: dict[int, list[dict[str, Any]]] = {sid: [] for sid in security_ids}
    all_trades: list[SimulatedTrade] = []
    all_blocked: list[SimulatedBlock] = []
    combined_curve: list[dict[str, Any]] = []
    pending_weights: dict[int, float] | None = None
    pending_signal_date: date | None = None

    for day in all_dates:
        bars_today = {
            sid: bars_by_sid_date[sid][day] for sid in security_ids if day in bars_by_sid_date[sid]
        }
        if pending_weights is not None and pending_signal_date is not None:
            cash = _apply_rebalance_orders(
                day=day,
                signal_date=pending_signal_date,
                bars_today=bars_today,
                target_weights=pending_weights,
                security_ids=security_ids,
                cash=cash,
                positions=positions,
                avg_cost=avg_cost,
                last_buy_date=last_buy_date,
                prev_close=last_close,
                last_close=last_close,
                realized_pnl=realized_pnl,
                trades_by_sid=trades_by_sid,
                all_trades=all_trades,
                blocked=all_blocked,
                fees=fees,
                slip=slip,
                rules_by_sid=rules_by_sid,
            )
            pending_weights = None

        for sid, bar in bars_today.items():
            visible_closes[sid].append(bar.close)
            visible_highs[sid].append(bar.high)
            visible_lows[sid].append(bar.low)
            last_close[sid] = bar.close

        if day in schedule:
            active = [
                sid
                for sid in security_ids
                if generate_signal(
                    strategy,
                    params,
                    visible_closes[sid],
                    visible_highs[sid],
                    visible_lows[sid],
                )
                == 1
            ]
            active_total = sum(normalized_weights[sid] for sid in active)
            if active and active_total > 0:
                pending_weights = {
                    sid: (normalized_weights[sid] / active_total if sid in active else 0.0)
                    for sid in security_ids
                }
            else:
                pending_weights = dict.fromkeys(security_ids, 0.0)
            pending_signal_date = day

        total_equity = cash
        for sid in security_ids:
            qty = positions[sid]
            px = last_close[sid]
            if px is not None and qty > 0:
                total_equity += qty * px
                unrealized = qty * px - avg_cost[sid] * qty
            else:
                unrealized = 0.0
            per_symbol_curves[sid].append(
                {
                    "date": day.isoformat(),
                    "equity": round(allocations[sid] + realized_pnl[sid] + unrealized, 2),
                }
            )
        combined_curve.append({"date": day.isoformat(), "equity": round(total_equity, 2)})

    symbols: list[PortfolioSymbolResult] = []
    for sid in security_ids:
        alloc = allocations[sid]
        final_qty = positions[sid]
        px = last_close[sid] or 0.0
        unrealized = final_qty * px - avg_cost[sid] * final_qty if final_qty > 0 else 0.0
        total_pnl = realized_pnl[sid] + unrealized
        trades = trades_by_sid[sid]
        sells = [t for t in trades if t.side == "SELL"]
        wins = sum(1 for t in sells if (t.realized_pnl or 0) > 0)
        sym_metrics = _compute_metrics(
            per_symbol_curves[sid], trades, alloc, risk_free_rate=risk_free_rate
        )
        info = meta.get(sid, {})
        rules = rules_by_sid[sid]
        symbols.append(
            PortfolioSymbolResult(
                security_id=sid,
                code=info.get("code"),
                name=info.get("name"),
                weight_pct=round(normalized_weights[sid] * 100, 2),
                allocation=alloc,
                final_equity=round(alloc + total_pnl, 2),
                total_return_pct=round(total_pnl / alloc * 100, 2) if alloc > 0 else 0.0,
                contribution_pct=round(total_pnl / initial_cash * 100, 2),
                trade_count=len(trades),
                win_rate_pct=round(wins / len(sells) * 100, 2) if sells else 0.0,
                max_drawdown_pct=sym_metrics.max_drawdown_pct,
                board_type=str(rules.get("board_type", "UNKNOWN")),
                limit_up_pct=float(rules.get("limit_up_pct", 10.0)),
            )
        )

    metrics = _compute_metrics(
        combined_curve,
        all_trades,
        initial_cash,
        skipped=pre_filtered,
        blocked=all_blocked,
        risk_free_rate=risk_free_rate,
    )
    benchmark: BenchmarkComparison | None = None
    if benchmark_bars is not None and benchmark_security_id is not None:
        benchmark = _compute_benchmark(
            benchmark_security_id,
            benchmark_bars,
            initial_cash,
            fees,
            risk_free_rate=risk_free_rate,
        )
        benchmark.excess_return_pct = round(
            metrics.total_return_pct - benchmark.total_return_pct, 2
        )
    return PortfolioBacktestResult(
        strategy=strategy,
        params=params,
        symbols=symbols,
        metrics=metrics,
        equity_curve=combined_curve,
        benchmark=benchmark,
        data_source=data_source,
        fee_model=fees,
        risk_free_rate=risk_free_rate,
        rebalance_freq=rebalance_freq.value,
    )
