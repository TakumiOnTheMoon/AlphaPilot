"""Pydantic v2 schemas for Phase G deterministic backtest API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.domain.backtest import StrategyName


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
