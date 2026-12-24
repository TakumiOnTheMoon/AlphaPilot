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
