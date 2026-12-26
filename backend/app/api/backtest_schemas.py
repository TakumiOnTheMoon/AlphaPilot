"""Pydantic v2 schemas for Phase G deterministic backtest API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.domain.backtest import (
    DEFAULT_RISK_FREE_RATE,
    GridSortBy,
    RebalanceFreq,
    StrategyName,
)


class StrategyOut(BaseModel):
    name: str
    label: str | None = None
    description: str
    parameters: dict[str, Any]


class BacktestRunCreate(BaseModel):
    security_id: int = Field(ge=1)
    strategy: StrategyName
    params: dict[str, Any] = Field(default_factory=dict)
    start_date: date | None = None
    end_date: date | None = None
    initial_cash: float = Field(default=100000.0, gt=0, le=100000000.0)
    fee_rate: float = Field(default=0.0003, ge=0, le=0.05)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    # Phase L: annual risk-free rate for Sharpe (default from settings, 2.0%).
    risk_free_rate: float | None = Field(default=None, ge=0, le=0.2)
    # Phase H (backward compatible defaults)
    market_rules: dict[str, Any] = Field(default_factory=dict)
    fee_model: dict[str, Any] = Field(default_factory=dict)
    benchmark_security_id: int | None = Field(default=None, ge=1)
    split_date: date | None = None
    in_sample_ratio: float | None = Field(default=None, gt=0, lt=1)
    # Phase Y: stateless (default) vs strict stateful_event execution model.
    execution_model: str = Field(
        default="stateless_target_weight",
        pattern="^(stateless_target_weight|stateful_event)$",
    )


class BacktestRunOut(BaseModel):
    id: int
    strategy_name: str
    params: dict[str, Any]
    security_id: int
    code: str
    name: str
    start_date: date
    end_date: date
    initial_cash: float
    fee_rate: float
    slippage_bps: float
    metrics: dict[str, Any]
    equity_curve: list[dict[str, Any]]
    trades: list[dict[str, Any]]
    data_source: str
    notice: str
    captured_at: datetime
    # Phase H fields
    market_rules: dict[str, Any] = Field(default_factory=dict)
    fee_model: dict[str, Any] = Field(default_factory=dict)
    benchmark_security_id: int | None = None
    benchmark_metrics: dict[str, Any] = Field(default_factory=dict)
    benchmark_curve: list[dict[str, Any]] = Field(default_factory=list)
    split_config: dict[str, Any] = Field(default_factory=dict)
    in_sample_metrics: dict[str, Any] = Field(default_factory=dict)
    oos_metrics: dict[str, Any] = Field(default_factory=dict)
    blocked_signals: list[dict[str, Any]] = Field(default_factory=list)
    # Phase R-2: returns distribution, rolling 60d metrics, top drawdowns.
    analytics: dict[str, Any] = Field(default_factory=dict)
    # Phase Y: execution model + stateful fill log & position stats.
    execution_model: str = "stateless_target_weight"
    execution_stats: dict[str, Any] = Field(default_factory=dict)
    simulated_fills: list[dict[str, Any]] = Field(default_factory=list)
    simulated_fills_truncated: bool = False


class GridSearchRequest(BaseModel):
    security_id: int = Field(ge=1)
    strategy: StrategyName
    param_grid: dict[str, list[Any]] | None = None
    start_date: date | None = None
    end_date: date | None = None
    initial_cash: float = Field(default=100000.0, gt=0, le=100000000.0)
    fee_rate: float = Field(default=0.0003, ge=0, le=0.05)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    risk_free_rate: float | None = Field(default=None, ge=0, le=0.2)
    market_rules: dict[str, Any] = Field(default_factory=dict)
    fee_model: dict[str, Any] = Field(default_factory=dict)
    split_date: date | None = None
    in_sample_ratio: float | None = Field(default=None, gt=0, lt=1)
    sort_by: GridSortBy = GridSortBy.IN_SAMPLE_TOTAL_RETURN
    persist: bool = False


class GridCandidateOut(BaseModel):
    rank: int
    params: dict[str, Any]
    in_sample_metrics: dict[str, Any]
    oos_metrics: dict[str, Any]
    oos_degradation: float


class GridSearchResponse(BaseModel):
    strategy: str
    total_combinations: int
    evaluated: int
    skipped_invalid: int
    max_combinations: int
    sort_by: str
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    split_config: dict[str, Any]
    market_rules: dict[str, Any]
    fee_model: dict[str, Any]
    rows: list[GridCandidateOut]
    notice: str
    persisted_run_ids: list[int] = Field(default_factory=list)


# ---- Phase N: multi-security equal-weight portfolio backtest ----


class PortfolioBacktestRequest(BaseModel):
    security_ids: list[int] = Field(min_length=2, max_length=10)
    strategy: StrategyName
    params: dict[str, Any] = Field(default_factory=dict)
    start_date: date | None = None
    end_date: date | None = None
    initial_cash: float = Field(default=100000.0, gt=0, le=100000000.0)
    fee_rate: float = Field(default=0.0003, ge=0, le=0.05)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    risk_free_rate: float | None = Field(default=None, ge=0, le=0.2)
    market_rules: dict[str, Any] = Field(default_factory=dict)
    fee_model: dict[str, Any] = Field(default_factory=dict)
    benchmark_security_id: int | None = Field(default=None, ge=1)
    rebalance_freq: RebalanceFreq = RebalanceFreq.NONE


class PortfolioSymbolOut(BaseModel):
    security_id: int
    code: str | None = None
    name: str | None = None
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


class PortfolioBacktestResponse(BaseModel):
    strategy: str
    params: dict[str, Any]
    symbols: list[PortfolioSymbolOut]
    metrics: dict[str, Any]
    equity_curve: list[dict[str, Any]]
    benchmark_security_id: int | None = None
    benchmark_metrics: dict[str, Any] = Field(default_factory=dict)
    benchmark_curve: list[dict[str, Any]] = Field(default_factory=list)
    data_source: str
    fee_model: dict[str, Any] = Field(default_factory=dict)
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    rebalance_freq: str = RebalanceFreq.NONE.value
    analytics: dict[str, Any] = Field(default_factory=dict)
    notice: str


# ---- Phase P: saved strategy presets (single / portfolio) ----


class StrategyPresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    mode: str = Field(default="single", pattern="^(single|portfolio)$")
    strategy_type: StrategyName
    params_json: dict[str, Any] = Field(default_factory=dict)
    symbols_json: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> StrategyPresetCreate:
        if self.mode == "portfolio":
            if not (2 <= len(self.symbols_json) <= 10):
                raise ValueError("portfolio preset requires 2~10 security ids")
            if len(set(self.symbols_json)) != len(self.symbols_json):
                raise ValueError("symbols_json must not contain duplicates")
        elif len(self.symbols_json) > 1:
            raise ValueError("single preset accepts at most one security id")
        return self


class StrategyPresetOut(BaseModel):
    id: int
    name: str
    mode: str
    strategy_type: str
    params_json: dict[str, Any] = Field(default_factory=dict)
    symbols_json: list[int] = Field(default_factory=list)
    created_at: datetime


# ---- Phase S: Walk-Forward + Monte Carlo robustness ----


class WalkForwardRequest(BaseModel):
    security_id: int = Field(ge=1)
    strategy: StrategyName
    param_grid: dict[str, list[Any]] | None = None
    train_days: int = Field(default=40, ge=2, le=1000)
    test_days: int = Field(default=10, ge=1, le=500)
    step_days: int = Field(default=10, ge=1, le=500)
    initial_cash: float = Field(default=100000.0, gt=0, le=100000000.0)
    fee_rate: float = Field(default=0.0003, ge=0, le=0.05)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    risk_free_rate: float | None = Field(default=None, ge=0, le=0.2)
    start_date: date | None = None
    end_date: date | None = None
    market_rules: dict[str, Any] = Field(default_factory=dict)
    fee_model: dict[str, Any] = Field(default_factory=dict)
    sort_by: GridSortBy = GridSortBy.IN_SAMPLE_TOTAL_RETURN
    max_combinations: int = Field(default=25, ge=1, le=25)


class WalkForwardWindowOut(BaseModel):
    window_index: int
    train_start: date
    train_end: date
    test_start: date
    test_end: date
    best_params: dict[str, Any]
    in_sample_metrics: dict[str, Any]
    oos_metrics: dict[str, Any]
    oos_degradation_pct: float
    is_candidates_evaluated: int = 0
    is_skipped_invalid: int = 0


class WalkForwardResponse(BaseModel):
    strategy: str
    train_days: int
    test_days: int
    step_days: int
    sort_by: str
    window_count: int
    windows: list[WalkForwardWindowOut]
    oos_equity_curve: list[dict[str, Any]]
    oos_metrics: dict[str, Any] = Field(default_factory=dict)
    avg_is_return_pct: float = 0.0
    avg_oos_return_pct: float = 0.0
    avg_is_sharpe: float = 0.0
    avg_oos_sharpe: float = 0.0
    avg_degradation_pct: float = 0.0
    avg_degradation_rate_pct: float = 0.0
    market_rules: dict[str, Any] = Field(default_factory=dict)
    fee_model: dict[str, Any] = Field(default_factory=dict)
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    notice: str


class MonteCarloRequest(BaseModel):
    run_id: int | None = Field(default=None, ge=1)
    returns: list[float] | None = None
    equity_curve: list[dict[str, Any]] | None = None
    n_paths: int = Field(default=500, ge=2, le=5000)
    seed: int = Field(default=42, ge=0, le=2147483647)
    horizon: int | None = Field(default=None, ge=1, le=2000)
    initial_equity: float = Field(default=100000.0, gt=0, le=100000000.0)

    @model_validator(mode="after")
    def _source(self) -> MonteCarloRequest:
        provided = sum(
            1 for value in (self.run_id, self.returns, self.equity_curve) if value is not None
        )
        if provided != 1:
            raise ValueError("run_id / returns / equity_curve 必须且只能提供一项")
        if self.equity_curve is not None and len(self.equity_curve) < 2:
            raise ValueError("equity_curve 至少需要 2 个净值点")
        return self


class FanPointOut(BaseModel):
    index: int
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float


class MonteCarloResponse(BaseModel):
    n_paths: int
    seed: int
    sample_size: int
    horizon: int
    initial_equity: float
    percentiles: list[float] = Field(default_factory=list)
    fan_curve: list[FanPointOut] = Field(default_factory=list)
    terminal_percentiles: dict[str, float] = Field(default_factory=dict)
    max_drawdown_percentiles: dict[str, float] = Field(default_factory=dict)
    extreme_max_drawdown_pct: float = 0.0
    tail_survival_probability: float = 0.0
    loss_probability: float = 0.0
    source: str = "returns"
    run_id: int | None = None
    notice: str


# ---- Phase S: saved backtest comparison ----


class BacktestCompareResponse(BaseModel):
    run_ids: list[int]
    aligned_dates: list[str] = Field(default_factory=list)
    date_range: dict[str, Any] = Field(default_factory=dict)
    items: list[dict[str, Any]] = Field(default_factory=list)
    curves: list[dict[str, Any]] = Field(default_factory=list)
    metric_matrix: list[dict[str, Any]] = Field(default_factory=list)
    best_by_metric: dict[str, int | None] = Field(default_factory=dict)
    notice: str


# ---- Phase U Stage 4: strategy combine + parameter heatmap ----


class PortfolioCombineItem(BaseModel):
    run_id: int = Field(ge=1)
    weight: float = Field(gt=0, le=1000000)


class PortfolioCombineRequest(BaseModel):
    items: list[PortfolioCombineItem] = Field(min_length=2, max_length=5)
    risk_free_rate: float | None = Field(default=None, ge=0, le=0.2)


class PortfolioCombineResponse(BaseModel):
    run_ids: list[int]
    weights: dict[str, float] = Field(default_factory=dict)
    aligned_dates: list[str] = Field(default_factory=list)
    date_range: dict[str, Any] = Field(default_factory=dict)
    equity_curve: list[dict[str, Any]] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    components: list[dict[str, Any]] = Field(default_factory=list)
    correlation: dict[str, Any] = Field(default_factory=dict)
    notice: str


class ParamHeatmapRequest(BaseModel):
    security_id: int = Field(ge=1)
    strategy: StrategyName
    x_param: str = Field(min_length=1, max_length=64)
    x_values: list[Any] = Field(min_length=2, max_length=6)
    y_param: str = Field(min_length=1, max_length=64)
    y_values: list[Any] = Field(min_length=2, max_length=6)
    fixed_params: dict[str, Any] = Field(default_factory=dict)
    metric: str = Field(default="sharpe", pattern="^(sharpe|annualized|max_drawdown)$")
    start_date: date | None = None
    end_date: date | None = None
    initial_cash: float = Field(default=100000.0, gt=0, le=100000000.0)
    fee_rate: float = Field(default=0.0003, ge=0, le=0.05)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    risk_free_rate: float | None = Field(default=None, ge=0, le=0.2)
    market_rules: dict[str, Any] = Field(default_factory=dict)
    fee_model: dict[str, Any] = Field(default_factory=dict)


class ParamHeatmapResponse(BaseModel):
    strategy: str
    x_param: str
    y_param: str
    x_values: list[Any] = Field(default_factory=list)
    y_values: list[Any] = Field(default_factory=list)
    metric: str
    metric_key: str
    metric_label: str
    higher_is_better: bool
    cells: list[dict[str, Any]] = Field(default_factory=list)
    evaluated_count: int = 0
    skipped_invalid: int = 0
    max_cells: int
    best_cell: dict[str, Any] = Field(default_factory=dict)
    plateau_analysis: dict[str, Any] = Field(default_factory=dict)
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    notice: str


# ---- Phase X: multi-strategy comparison on a single symbol ----


class CompareStrategyConfig(BaseModel):
    strategy: StrategyName
    params: dict[str, Any] = Field(default_factory=dict)


class CompareStrategiesRequest(BaseModel):
    security_id: int | None = Field(default=None, ge=1)
    # F08 alias: `symbol` is equivalent to `security_id`.
    symbol: int | None = Field(default=None, ge=1)
    strategies: list[CompareStrategyConfig] | None = None
    start_date: date | None = None
    end_date: date | None = None
    initial_cash: float = Field(default=100000.0, gt=0, le=100000000.0)
    # F08 aliases: initial_capital / fee_bps (1 bp = 0.01%).
    initial_capital: float | None = Field(default=None, gt=0, le=100000000.0)
    fee_rate: float = Field(default=0.0003, ge=0, le=0.05)
    fee_bps: float | None = Field(default=None, ge=0, le=500)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    risk_free_rate: float | None = Field(default=None, ge=0, le=0.2)
    # F08: defaults to existing stateless_target_weight for zero regression.
    execution_mode: str = Field(
        default="stateless_target_weight",
        pattern="^(stateless_target_weight|stateful_event|stateless|stateful)$",
    )
    market_rules: dict[str, Any] = Field(default_factory=dict)
    fee_model: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _normalize(self) -> CompareStrategiesRequest:
        if self.security_id is None:
            self.security_id = self.symbol
        if self.security_id is None:
            raise ValueError("必须提供 symbol 或 security_id")
        if self.initial_capital is not None:
            self.initial_cash = self.initial_capital
        if self.fee_bps is not None:
            self.fee_rate = self.fee_bps / 10000.0
        if self.execution_mode == "stateless":
            self.execution_mode = "stateless_target_weight"
        elif self.execution_mode == "stateful":
            self.execution_mode = "stateful_event"
        return self


class CompareStrategyRowOut(BaseModel):
    strategy: str
    label: str
    params: dict[str, Any] = Field(default_factory=dict)
    execution_model: str
    caveat: str
    status: str = "ok"
    metrics: dict[str, Any] = Field(default_factory=dict)
    equity_curve: list[dict[str, Any]] = Field(default_factory=list)
    trades: list[dict[str, Any]] = Field(default_factory=list)


class CompareStrategiesResponse(BaseModel):
    security_id: int
    code: str | None = None
    name: str | None = None
    rows: list[CompareStrategyRowOut] = Field(default_factory=list)
    best_sharpe: str | None = None
    lowest_drawdown: str | None = None
    best_sharpe_strategy: str | None = None
    lowest_drawdown_strategy: str | None = None
    execution_model: str
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    notice: str


# ---- Phase X Stage 5: multi-strategy weight mixer + correlation matrix ----


class PortfolioMixItem(BaseModel):
    strategy: str = Field(min_length=1, max_length=64)
    label: str | None = Field(default=None, max_length=128)
    weight: float = Field(ge=0, le=1000000)
    run_id: int | None = Field(default=None, ge=1)
    returns: list[float] | None = None


class PortfolioMixRequest(BaseModel):
    items: list[PortfolioMixItem] = Field(min_length=1, max_length=10)
    risk_free_rate: float | None = Field(default=None, ge=0, le=0.2)


class PortfolioMixResponse(BaseModel):
    weights: dict[str, float] = Field(default_factory=dict)
    total_return_pct: float = 0.0
    annualized_return_pct: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown_pct: float = 0.0
    bar_count: int = 0
    equity_curve: list[float] = Field(default_factory=list)
    correlation_matrix: dict[str, dict[str, float | None]] = Field(default_factory=dict)
    correlation_labels: list[str] = Field(default_factory=list)
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    notice: str


# ---- F10: multi-strategy weighted blend ----


class BlendStrategiesRequest(BaseModel):
    symbol: int | None = Field(default=None, ge=1)
    security_id: int | None = Field(default=None, ge=1)
    start_date: date | None = None
    end_date: date | None = None
    weights: dict[str, float] = Field(default_factory=dict)
    execution_mode: str = Field(
        default="stateless_target_weight",
        pattern="^(stateless_target_weight|stateful_event|stateless|stateful)$",
    )
    initial_cash: float = Field(default=100000.0, gt=0, le=100000000.0)
    initial_capital: float | None = Field(default=None, gt=0, le=100000000.0)
    fee_rate: float = Field(default=0.0003, ge=0, le=0.05)
    fee_bps: float | None = Field(default=None, ge=0, le=500)
    slippage_bps: float = Field(default=5.0, ge=0, le=500)
    market_rules: dict[str, Any] = Field(default_factory=dict)
    fee_model: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _normalize(self) -> BlendStrategiesRequest:
        if self.security_id is None:
            self.security_id = self.symbol
        if self.security_id is None:
            raise ValueError("必须提供 symbol 或 security_id")
        if len(self.weights) < 2:
            raise ValueError("weights 至少需要 2 个策略")
        if self.initial_capital is not None:
            self.initial_cash = self.initial_capital
        if self.fee_bps is not None:
            self.fee_rate = self.fee_bps / 10000.0
        if self.execution_mode == "stateless":
            self.execution_mode = "stateless_target_weight"
        elif self.execution_mode == "stateful":
            self.execution_mode = "stateful_event"
        return self


# ---- F11: Markdown backtest research report export ----


class ReportExportRequest(BaseModel):
    symbol: int | None = Field(default=None, ge=1)
    security_id: int | None = Field(default=None, ge=1)
    start_date: date | None = None
    end_date: date | None = None
    weights: dict[str, float] | None = None
    execution_mode: str = Field(
        default="stateless_target_weight",
        pattern="^(stateless_target_weight|stateful_event|stateless|stateful)$",
    )

    @model_validator(mode="after")
    def _normalize(self) -> ReportExportRequest:
        if self.security_id is None:
            self.security_id = self.symbol
        if self.security_id is None:
            raise ValueError("必须提供 symbol 或 security_id")
        if self.execution_mode == "stateless":
            self.execution_mode = "stateless_target_weight"
        elif self.execution_mode == "stateful":
            self.execution_mode = "stateful_event"
        return self


class BlendStrategiesResponse(BaseModel):
    symbol: int
    execution_model: str
    normalized_weights: dict[str, float] = Field(default_factory=dict)
    blended_metrics: dict[str, Any] = Field(default_factory=dict)
    dates: list[str] = Field(default_factory=list)
    blended_curve: list[float] = Field(default_factory=list)
    strategy_curves: dict[str, list[float]] = Field(default_factory=dict)
    degraded_strategies: list[str] = Field(default_factory=list)
    notice: str


# ---- F12: portfolio risk attribution ----


class BlendAttributionResponse(BaseModel):
    symbol: int
    execution_model: str
    dates: list[str] = Field(default_factory=list)
    top_drawdowns: list[dict[str, Any]] = Field(default_factory=list)
    monthly: dict[str, Any] = Field(default_factory=dict)
    contributions: list[dict[str, Any]] = Field(default_factory=list)
    blended_total_return_pct: float = 0.0
    total_contribution_pct: float = 0.0
    notice: str
