"""Pydantic v2 schemas for Phase M CSV import preview/commit and portfolio attribution."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class CsvImportPreviewRequest(BaseModel):
    """CSV text payload (or filename) sent for a read-only preview (no DB writes)."""

    csv_text: str = Field(min_length=1)
    account_id: int | None = None


class CsvPreviewRowOut(BaseModel):
    row_number: int
    trade_date: date
    code: str
    side: str
    quantity: float
    price: float
    commission: float
    stamp_tax: float
    transfer_fee: float
    note: str | None = None
    import_hash: str
    duplicate: bool = False


class CsvPreviewErrorOut(BaseModel):
    row_number: int
    reason: str


class CsvImportPreviewResponse(BaseModel):
    total_rows: int
    valid_count: int
    duplicate_count: int
    error_count: int
    affected_security_count: int
    header_map: dict[str, str] = {}
    valid_rows: list[CsvPreviewRowOut] = []
    duplicate_rows: list[CsvPreviewRowOut] = []
    errors: list[CsvPreviewErrorOut] = []
    account_id: int | None = None


class CsvImportCommitRequest(BaseModel):
    """Commit only preview-passed rows (duplicates are skipped server-side)."""

    csv_text: str = Field(min_length=1)
    account_id: int | None = None


class CsvImportCommitResponse(BaseModel):
    inserted_count: int
    skipped_duplicate_count: int
    skipped_error_count: int
    affected_security_count: int
    inserted_ids: list[int] = []
    account_id: int | None = None


class BoardWeightOut(BaseModel):
    board_type: str
    market_value: float
    weight_pct: float
    position_count: int


class AttributionItemOut(BaseModel):
    security_id: int
    code: str
    name: str
    board_type: str
    quantity: float
    market_value: float | None = None
    total_cost: float
    unrealized_pnl: float | None = None
    realized_pnl: float
    fees: float
    contribution: float
    dividends: float = 0.0
    industry: str | None = None


class IndustryWeightOut(BaseModel):
    industry: str
    market_value: float
    weight_pct: float
    position_count: int


class BenchmarkComparisonOut(BaseModel):
    benchmark_security_id: int | None = None
    benchmark_code: str | None = None
    benchmark_name: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    invested_cost: float = 0.0
    portfolio_total_return_pct: float | None = None
    benchmark_total_return_pct: float | None = None
    excess_return_pct: float | None = None
    portfolio_max_drawdown_pct: float | None = None
    benchmark_max_drawdown_pct: float | None = None
    note: str = ""


class PortfolioAttributionResponse(BaseModel):
    data_source: str
    cost_basis_method: str
    attribution_note: str
    valuation_note: str
    realized_pnl: float
    unrealized_pnl: float | None = None
    total_fees: float
    dividends: float
    cash_flow: float
    total_market_value: float
    total_cost: float
    board_weights: list[BoardWeightOut] = []
    industry_weights: list[IndustryWeightOut] = []
    benchmark_comparison: BenchmarkComparisonOut | None = None
    top_gainers: list[AttributionItemOut] = []
    top_losers: list[AttributionItemOut] = []
    items: list[AttributionItemOut] = []
