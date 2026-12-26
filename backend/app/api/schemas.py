"""Pydantic v2 response schemas for Phase B API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.domain.factor_engine import DEFAULT_ENGINE_WEIGHTS


class SecuritySummary(BaseModel):
    security_id: int
    code: str
    exchange: str
    name: str
    security_type: str
    listing_status: str
    industry: str | None = None
    latest_close: float | None = None
    latest_trade_date: date | None = None
    change_pct: float | None = None
    quality_status: str | None = None
    source: str | None = None


class SecurityListResponse(BaseModel):
    items: list[SecuritySummary]
    total: int
    limit: int
    offset: int


class BarPoint(BaseModel):
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: float
    amount: float
    adjust_type: str
    business_time: date
    disclosed_at: datetime | None
    captured_at: datetime
    source: str
    source_version: str | None
    revision: int
    quality_status: str
    is_conflict: bool


class SecurityDetail(BaseModel):
    security_id: int
    code: str
    exchange: str
    name: str
    security_type: str
    listing_status: str
    industry: str | None = None
    currency: str
    listing_date: date | None = None
    source: str | None = None
    latest: BarPoint | None = None
    quality_status: str | None = None


class BarsResponse(BaseModel):
    security_id: int
    adjust_type: str
    as_of: datetime | None
    items: list[BarPoint]
    total: int


class WatchlistItemOut(BaseModel):
    id: int
    security_id: int
    code: str
    exchange: str
    name: str
    industry: str | None = None
    latest_close: float | None = None
    change_pct: float | None = None
    quality_status: str | None = None
    sort_order: int
    note: str | None = None
    tags: list[str] = Field(default_factory=list)
    tags_json: list[str] = Field(default_factory=list)
    added_at: datetime


class WatchlistOut(BaseModel):
    id: int
    name: str
    is_default: bool
    items: list[WatchlistItemOut]


class WatchlistItemCreate(BaseModel):
    security_id: int
    note: str | None = None
    sort_order: int = 0
    tags: list[str] = Field(default_factory=list)


class WatchlistItemUpdate(BaseModel):
    note: str | None = None
    tags: list[str] | None = None


class WatchlistTagsIn(BaseModel):
    tags: list[str] = Field(default_factory=list)


class MarketSearchItem(BaseModel):
    security_id: int
    code: str
    exchange: str
    name: str
    security_type: str
    industry: str | None = None
    latest_close: float | None = None
    latest_trade_date: date | None = None
    change_pct: float | None = None
    quality_status: str | None = None


class MarketSearchResponse(BaseModel):
    query: str
    items: list[MarketSearchItem]
    total: int
    limit: int = 10


class MarketOverview(BaseModel):
    mock_data: bool
    universe_size: int
    index_count: int
    latest_disclosed_at: datetime | None
    latest_trade_date: date | None
    quality_alert_count: int
    conflict_count: int
    last_job_status: str | None
    indices: list[SecuritySummary]
    top_movers: list[SecuritySummary]


class JobRunOut(BaseModel):
    id: int
    job_name: str
    status: str
    attempt: int
    started_at: datetime | None
    finished_at: datetime | None
    rows_processed: int
    error: str | None = None


class ProviderHealthOut(BaseModel):
    name: str
    healthy: bool
    message: str
    is_mock: bool
    usage_boundary: str | None = None
    capabilities: dict[str, Any] = Field(default_factory=dict)
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class DataHealthResponse(BaseModel):
    mock_data: bool
    active_provider_mode: str = "mock"
    provider: ProviderHealthOut
    job_runs: list[JobRunOut]
    quality_alert_count: int
    conflict_count: int
    latest_disclosed_at: datetime | None
    # Phase R-3: analysis readiness (factor scoring / correlation need trusted history).
    stock_count: int = 0
    trusted_bar_count: int = 0
    quality_ok_pct: float | None = None
    analysis_ready_symbols: int = 0
    latest_trade_date: date | None = None


# ---- Phase W: per-symbol analytics snapshots ----


class SymbolAnalyticsSnapshotOut(BaseModel):
    id: int
    symbol: str
    as_of_date: date
    metrics_json: dict[str, Any] = Field(default_factory=dict)
    data_source: str = "mock"
    benchmark_symbol: str | None = None
    alpha_annualized: float | None = None
    correlation_to_benchmark: float | None = None
    benchmark_window_days: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    notice: str | None = None


class SymbolAnalyticsSnapshotRequest(BaseModel):
    """Optional body for POST .../analytics/snapshot (benchmark is optional)."""

    benchmark_symbol: str | None = Field(default=None, max_length=32)


class AnalyticsSnapshotDiffResponse(BaseModel):
    symbol: str
    has_diff: bool = False
    from_date: date | None = None
    to_date: date | None = None
    before: dict[str, Any] = Field(default_factory=dict)
    after: dict[str, Any] = Field(default_factory=dict)
    delta: dict[str, float | None] = Field(default_factory=dict)
    notice: str = "单标的快照差异对比仅基于已入库可信日线，用于研究辅助，不构成投资建议。"


class AnalyticsLeaderboardRow(BaseModel):
    symbol: str
    security_id: int | None = None
    code: str | None = None
    name: str | None = None
    as_of_date: date
    trend_score: float | None = None
    sharpe_ratio: float | None = None
    annualized_volatility_pct: float | None = None
    max_drawdown_pct: float | None = None
    beta: float | None = None
    alpha_annualized: float | None = None
    correlation_to_benchmark: float | None = None
    benchmark_symbol: str | None = None
    data_source: str | None = None


class AnalyticsLeaderboardResponse(BaseModel):
    sort_by: str
    order: str = "desc"
    tag: str | None = None
    limit: int = 50
    total: int = 0
    items: list[AnalyticsLeaderboardRow] = Field(default_factory=list)
    notice: str | None = None


class SymbolAnalyticsHistoryResponse(BaseModel):
    symbol: str
    items: list[SymbolAnalyticsSnapshotOut]
    total: int
    limit: int = 30
    notice: str | None = None


class SnapshotBatchRequest(BaseModel):
    """Optional body for POST /research/snapshots/batch."""

    symbols: list[int] | None = None
    tag: str | None = Field(default=None, max_length=64)
    benchmark_symbol: str | None = Field(default=None, max_length=32)
    dry_run: bool = False


class SnapshotBatchError(BaseModel):
    symbol: int
    error: str


class SnapshotBatchResponse(BaseModel):
    status: str
    dry_run: bool = False
    lock_acquired: bool = True
    requested: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    targets: list[int] = Field(default_factory=list)
    errors: list[SnapshotBatchError] = Field(default_factory=list)
    results: list[dict[str, Any]] = Field(default_factory=list)
    run_id: int | None = None
    duration_ms: int = 0
    details: dict[str, Any] = Field(default_factory=dict)
    notice: str | None = None


class SnapshotBatchStatusResponse(BaseModel):
    has_run: bool = False
    status: str | None = None
    run_id: int | None = None
    trigger_type: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    records_added: int = 0
    error_message: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    notice: str | None = None


# ---- F06: latest 5-strategy signal summary ----


class StrategySignalOut(BaseModel):
    strategy: str
    label: str
    status: str  # long | flat | insufficient_data
    target_exposure: int | None = None
    description: str
    required_bars: int
    available_bars: int


class LatestSignalsResponse(BaseModel):
    symbol: str
    code: str | None = None
    name: str | None = None
    as_of_date: str | None = None
    data_source: str | None = None
    execution_mode: str = "stateless"
    methodology_note: str = ""
    items: list[StrategySignalOut] = Field(default_factory=list)
    notice: str


# ---- F07: multi-symbol 5-strategy signal matrix ----


class SignalMatrixRequest(BaseModel):
    symbols: list[int] = Field(default_factory=list, max_length=100)
    tag: str | None = Field(default=None, max_length=64)
    execution_mode: str = Field(default="stateless", pattern="^(stateless|stateful_event)$")


class SignalMatrixRowOut(BaseModel):
    symbol: str
    code: str | None = None
    name: str | None = None
    as_of_date: str | None = None
    signals: list[StrategySignalOut] = Field(default_factory=list)
    long_count: int = 0
    flat_count: int = 0
    insufficient_count: int = 0


class SignalMatrixResponse(BaseModel):
    execution_mode: str = "stateless"
    items: list[SignalMatrixRowOut] = Field(default_factory=list)
    total_symbols: int = 0
    total_long: int = 0
    total_flat: int = 0
    total_insufficient: int = 0
    notice: str


# ---- F09: multi-symbol return correlation matrix ----


class CorrelationMatrixRequest(BaseModel):
    symbols: list[int] = Field(default_factory=list, max_length=100)
    lookback_days: int = Field(default=120, ge=20, le=750)


class CorrelationPairSummary(BaseModel):
    a: str
    b: str
    correlation: float


class CorrelationMatrixSummaryOut(BaseModel):
    avg_pairwise_corr: float | None = None
    max_pair: CorrelationPairSummary | None = None
    min_pair: CorrelationPairSummary | None = None
    overlap_days: int = 0


class CorrelationMatrixResponse(BaseModel):
    symbols: list[str] = Field(default_factory=list)
    security_ids: list[int] = Field(default_factory=list)
    matrix: list[list[float | None]] = Field(default_factory=list)
    summary: CorrelationMatrixSummaryOut = Field(default_factory=CorrelationMatrixSummaryOut)
    overlap_days: int = 0
    lookback_days: int = 120
    notice: str


# ---- F13: zero-side-effect watchlist daily digest preview ----


class DigestPreviewRequest(BaseModel):
    symbols: list[int] | None = Field(default=None, max_length=100)
    tag: str | None = Field(default=None, max_length=64)


class DigestPreviewResponse(BaseModel):
    as_of: str
    symbols: list[str] = Field(default_factory=list)
    resonance: list[dict[str, Any]] = Field(default_factory=list)
    snapshot_changes: list[dict[str, Any]] = Field(default_factory=list)
    quality_audit: dict[str, Any] = Field(default_factory=dict)
    markdown_summary: str
    notice: str


# ---- F14/F15: multi-factor scorecard & validation ----


class FactorScoreRequest(BaseModel):
    symbols: list[int] | None = Field(default=None, max_length=200)
    tag: str | None = Field(default=None, max_length=64)
    weights: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_ENGINE_WEIGHTS))
    normalization: str = Field(default="zscore", pattern="^(zscore|minmax)$")
    filters: dict[str, float] | None = None


class FactorScoreRowOut(BaseModel):
    symbol: str
    code: str | None = None
    name: str | None = None
    rank: int | None = None
    total_score: float
    passed_filters: bool
    rsi: float | None = None
    factor_breakdown: dict[str, Any] = Field(default_factory=dict)


class FactorScoreResponse(BaseModel):
    scored_rows: list[FactorScoreRowOut] = Field(default_factory=list)
    filtered_out_count: int = 0
    factor_coverage: dict[str, float] = Field(default_factory=dict)
    weights: dict[str, float] = Field(default_factory=dict)
    normalization: str = "zscore"
    filters: dict[str, float] = Field(default_factory=dict)
    notice: str


class FactorValidationResponse(BaseModel):
    has_validation: bool = False
    reason: str | None = None
    total_symbols: int = 0
    groups: list[dict[str, Any]] = Field(default_factory=list)
    top_vs_bottom_spread_pct: float | None = None
    notice: str
