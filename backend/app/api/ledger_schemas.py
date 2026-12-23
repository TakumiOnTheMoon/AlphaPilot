"""Pydantic v2 schemas for Phase C accounts, append-only ledger and derived positions."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.db.enums import TransactionType


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    currency: str = Field(default="CNY", max_length=8)
    benchmark_note: str | None = None
    is_default: bool = False


class AccountOut(BaseModel):
    id: int
    name: str
    currency: str
    benchmark_note: str | None = None
    is_default: bool
    created_at: datetime


class TransactionCreate(BaseModel):
    account_id: int
    security_id: int | None = None
    tx_type: TransactionType
    quantity: float | None = None
    price: float | None = None
    fee: float = 0.0
    tax: float = 0.0
    other_fee: float = 0.0
    business_time: datetime | None = None
    idempotency_key: str | None = Field(default=None, max_length=256)
    note: str | None = None
    reason: str | None = None


class TransactionOut(BaseModel):
    id: int
    account_id: int
    security_id: int | None = None
    tx_type: str
    quantity: float | None = None
    price: float | None = None
    fee: float
    tax: float
    other_fee: float
    business_time: datetime
    captured_at: datetime
    idempotency_key: str
    reverses_tx_id: int | None = None
    note: str | None = None
    reason: str | None = None
    is_reversed: bool = False


class TransactionListResponse(BaseModel):
    items: list[TransactionOut]
    total: int
    limit: int
    offset: int


class PositionOut(BaseModel):
    security_id: int
    code: str
    exchange: str
    name: str
    industry: str | None = None
    quantity: float
    avg_cost: float
    total_cost: float
    latest_close: float | None = None
    latest_trade_date: date | None = None
    market_value: float | None = None
    unrealized_pnl: float | None = None
    unrealized_pnl_pct: float | None = None
    realized_pnl: float
    cash_flow: float
    dividends: float
    fees: float
    quality_status: str | None = None


class PortfolioSummaryOut(BaseModel):
    total_market_value: float
    total_cost: float
    realized_pnl: float
    unrealized_pnl: float | None = None
    cash_flow: float
    dividends: float
    fees: float
    position_count: int
    transaction_count: int
    active_transaction_count: int


class PortfolioPositionsResponse(BaseModel):
    data_source: str
    cost_basis_method: str
    fee_inclusive_cost: bool
    cost_basis_note: str
    valuation_note: str
    summary: PortfolioSummaryOut
    positions: list[PositionOut]
