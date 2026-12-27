"""ORM models for Phase A data foundation.

Aligned with ADR-0004 (temporal semantics), ADR-0005 (market data model:
internal security_id, raw/normalized layers, multi-source conflict
preservation, revision tracking, quality status), ADR-0007 (job runs).
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class SecurityMaster(Base, TimestampMixin):
    """Unified security identity (ADR-0005: internal security_id; not stock code alone)."""

    __tablename__ = "security_master"

    security_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exchange: Mapped[str] = mapped_column(String(8), nullable=False)
    market: Mapped[str] = mapped_column(String(16), nullable=False, default="CN")
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    security_type: Mapped[str] = mapped_column(String(16), nullable=False, default="stock")
    listing_status: Mapped[str] = mapped_column(String(16), nullable=False, default="listed")
    industry: Mapped[str | None] = mapped_column(String(64), nullable=True)
    listing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    delisting_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="CNY")
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_identifiers: Mapped[str | None] = mapped_column(Text, nullable=True)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)

    __table_args__ = (
        UniqueConstraint("code", "exchange", name="uq_security_master_code_exchange"),
    )


class TradingCalendar(Base, TimestampMixin):
    """Exchange-specific trading calendar (ADR-0004)."""

    __tablename__ = "trading_calendar"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exchange: Mapped[str] = mapped_column(String(8), nullable=False, default="SH")
    calendar_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_trading_day: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    session_type: Mapped[str] = mapped_column(String(16), nullable=False, default="closed")
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("exchange", "calendar_date", name="uq_trading_calendar_exchange_date"),
    )


class RawMarketData(Base, TimestampMixin):
    """Raw provider records, preserved as-is (ADR-0005 raw layer)."""

    __tablename__ = "raw_market_data"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    security_id: Mapped[int | None] = mapped_column(
        ForeignKey("security_master.security_id"), nullable=True
    )
    raw_security_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payload: Mapped[str] = mapped_column(Text, nullable=False)  # raw JSON
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    source_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    ingestion_run_id: Mapped[int | None] = mapped_column(ForeignKey("job_runs.id"), nullable=True)


class MarketBar(Base, TimestampMixin):
    """Normalized daily bars (ADR-0004/0005). Multi-source + revision preserved."""

    __tablename__ = "market_bars"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("security_master.security_id"), nullable=False
    )
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    open: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[float] = mapped_column(Float, nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    adjust_type: Mapped[str] = mapped_column(String(8), nullable=False, default="none")

    # Temporal semantics (ADR-0004)
    business_time: Mapped[date] = mapped_column(Date, nullable=False)
    disclosed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Provenance / source (ADR-0005)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    source_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Quality / conflict
    quality_status: Mapped[str] = mapped_column(String(24), nullable=False, default="ok")
    is_conflict: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ingestion_run_id: Mapped[int | None] = mapped_column(ForeignKey("job_runs.id"), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "security_id",
            "trade_date",
            "adjust_type",
            "source",
            "revision",
            name="uq_market_bars_natural_key",
        ),
    )


class JobRun(Base, TimestampMixin):
    """Scheduler/job execution records: idempotency, lock, status (ADR-0007)."""

    __tablename__ = "job_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_name: Mapped[str] = mapped_column(String(128), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    rows_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_job_runs_idempotency_key"),)


class Watchlist(Base, TimestampMixin):
    """User watchlist group (Phase B; single-user local mode)."""

    __tablename__ = "watchlists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (UniqueConstraint("name", name="uq_watchlists_name"),)


class WatchlistItem(Base, TimestampMixin):
    """A security in a watchlist (Phase B)."""

    __tablename__ = "watchlist_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    watchlist_id: Mapped[int] = mapped_column(ForeignKey("watchlists.id"), nullable=False)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("security_master.security_id"), nullable=False
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("watchlist_id", "security_id", name="uq_watchlist_items_wl_sec"),
        Index("ix_watchlist_items_tags_json", "tags_json", postgresql_using="gin"),
    )


class Account(Base, TimestampMixin):
    """Ledger account ownership (Phase C / ADR-0009).

    Only bookkeeping metadata — NEVER broker login credentials, tokens or API keys (R2/R5).
    """

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="CNY")
    benchmark_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (UniqueConstraint("name", name="uq_accounts_name"),)


class LedgerTransaction(Base, TimestampMixin):
    """Append-only ledger fact (Phase C / ADR-0009).

    Positions are NEVER stored as a mutable source of truth; they are derived by replaying
    these transactions in chronological order. Corrections use REVERSAL rows referencing
    `reverses_tx_id`, never physical deletion.
    """

    __tablename__ = "ledger_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), nullable=False)
    security_id: Mapped[int | None] = mapped_column(
        ForeignKey("security_master.security_id"), nullable=True
    )
    tx_type: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[float | None] = mapped_column(Float, nullable=True)
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    fee: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tax: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    other_fee: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    business_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(256), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    external_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reverses_tx_id: Mapped[int | None] = mapped_column(
        ForeignKey("ledger_transactions.id"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_ledger_transactions_idempotency_key"),
    )


class AiResearchNote(Base, TimestampMixin):
    """Phase D: read-only research snapshot with full evidence chain (ADR-0008)."""

    __tablename__ = "ai_research_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("security_master.security_id"), nullable=False
    )
    query_params: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    as_of: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="deterministic_mock")
    model: Mapped[str] = mapped_column(String(64), nullable=False, default="deterministic-rules-v1")
    prompt_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="evidence-brief-v1"
    )
    input_snapshot: Mapped[str] = mapped_column(String(128), nullable=False)
    data_snapshot: Mapped[str] = mapped_column(String(128), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    output: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="success")
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AlertRule(Base, TimestampMixin):
    """Phase E: user-configured observation rule (structured params only; never eval code)."""

    __tablename__ = "alert_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    security_id: Mapped[int | None] = mapped_column(
        ForeignKey("security_master.security_id"), nullable=True
    )
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cooldown_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    last_triggered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (UniqueConstraint("name", name="uq_alert_rules_name"),)


class AlertEvent(Base, TimestampMixin):
    """Phase E: triggered in-app notification with immutable evidence snapshot."""

    __tablename__ = "alert_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("alert_rules.id", ondelete="SET NULL"), nullable=True
    )
    rule_name: Mapped[str] = mapped_column(String(128), nullable=False)
    security_id: Mapped[int | None] = mapped_column(
        ForeignKey("security_master.security_id"), nullable=True
    )
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    business_time: Mapped[date | None] = mapped_column(Date, nullable=True)
    disclosed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(256), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="in_app")
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_alert_events_idempotency_key"),)


class BacktestRun(Base, TimestampMixin):
    """Phase G: deterministic simulation run (never writes to ledger_transactions)."""

    __tablename__ = "backtest_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    strategy_name: Mapped[str] = mapped_column(String(32), nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("security_master.security_id"), nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    initial_cash: Mapped[float] = mapped_column(Float, nullable=False)
    fee_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0003)
    slippage_bps: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    equity_curve: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    trades: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False, default="mock")
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Phase H: A-share realism, full fee model, benchmark and IS/OOS split.
    market_rules: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    fee_model: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    benchmark_security_id: Mapped[int | None] = mapped_column(
        ForeignKey("security_master.security_id"), nullable=True
    )
    benchmark_metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    benchmark_curve: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    split_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    in_sample_metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    oos_metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    blocked_signals: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)


class MarketSyncRun(Base, TimestampMixin):
    """Phase K: per-run AKShare sync audit (trigger, status, partial errors, job linkage)."""

    __tablename__ = "market_sync_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="akshare")
    trigger: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    targets_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bars_written: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    job_run_id: Mapped[int | None] = mapped_column(ForeignKey("job_runs.id"), nullable=True)


class User(Base, TimestampMixin):
    """Phase N/O: local login user (password stored only as a PBKDF2 hash).

    Default deployment runs single-user without auth (AUTH_REQUIRED=false); enabling
    AUTH_REQUIRED=true gates personal write endpoints behind a session cookie.
    Phase O adds optional TOTP 2FA (encrypted secret + PBKDF2-hashed recovery codes).
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="admin")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    totp_secret_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    totp_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    recovery_codes_hashes: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    __table_args__ = (UniqueConstraint("username", name="uq_users_username"),)


class StrategyPreset(Base, TimestampMixin):
    """Phase P: saved backtest strategy preset (single or portfolio mode).

    Stores only structured params/symbols (never executable code); writing a preset
    never touches the ledger or triggers a real trade.
    """

    __tablename__ = "strategy_presets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="single")
    strategy_type: Mapped[str] = mapped_column(String(32), nullable=False)
    params_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    symbols_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    __table_args__ = (UniqueConstraint("name", "mode", name="uq_strategy_presets_name_mode"),)


class UserPasskey(Base, TimestampMixin):
    """Phase O: WebAuthn passkey binding for a user (one row per credential)."""

    __tablename__ = "user_passkeys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    credential_id: Mapped[str] = mapped_column(String(512), nullable=False)
    public_key: Mapped[str] = mapped_column(Text, nullable=False)
    sign_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    transports: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    device_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (UniqueConstraint("credential_id", name="uq_user_passkeys_credential_id"),)


class PortfolioAccount(Base, TimestampMixin):
    """Phase Q: multi-account registry for the investment ledger (bookkeeping metadata only).

    NEVER stores broker credentials, tokens or API keys (R2/R5). The append-only
    ``ledger_transactions.account_id`` still references ``accounts``; this registry adds
    human-facing labels (broker, default flag, note) and drives the `/portfolio`
    account switcher and aggregated summary view.
    """

    __tablename__ = "portfolio_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    broker_label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="CNY")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (UniqueConstraint("name", name="uq_portfolio_accounts_name"),)


class ScreenerPreset(Base, TimestampMixin):
    """Phase R: saved screener configuration (structured filters + factor weights only).

    Configuration only — never executes code, never writes the ledger or places orders.
    """

    __tablename__ = "screener_presets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    filters_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    weights_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    __table_args__ = (UniqueConstraint("name", name="uq_screener_presets_name"),)


class DailyDigest(Base, TimestampMixin):
    """Phase Q Stage 3: deterministic daily research digest snapshot (no news/financials).

    Generated only from data already stored in AlphaPilot (market bars, watchlists,
    portfolio ledger replay, alert events). One digest row per trade date; regenerating
    the same date updates the snapshot in place. Never writes the ledger or places orders.
    """

    __tablename__ = "daily_digests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    sections: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    warnings: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    market_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    portfolio_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    alert_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    evidence_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False, default="mock")
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (UniqueConstraint("trade_date", name="uq_daily_digests_trade_date"),)


class SyncJobRun(Base, TimestampMixin):
    """Phase T: audit log for the unattended post-close sync pipeline."""

    __tablename__ = "sync_job_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_name: Mapped[str] = mapped_column(String(128), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    records_added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    details_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    __table_args__ = (
        Index("ix_sync_job_runs_started_at", "started_at"),
        Index("ix_sync_job_runs_status", "status"),
    )


class AuthSession(Base):
    """Phase U: server-tracked login session for listing/revoking active devices."""

    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("session_id", name="uq_auth_sessions_session_id"),
        Index("ix_auth_sessions_user_id", "user_id"),
        Index("ix_auth_sessions_revoked_at", "revoked_at"),
    )


class AuthAuditLog(Base):
    """Phase U: login/session audit events (never stores passwords or tokens)."""

    __tablename__ = "auth_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_auth_audit_logs_created_at", "created_at"),
        Index("ix_auth_audit_logs_user_id", "user_id"),
    )


class SymbolAnalyticsSnapshot(Base, TimestampMixin):
    """Phase W: persisted per-symbol analytics snapshot (idempotent by symbol + as_of_date).

    Stores only derived research metrics (volatility/beta/sharpe/drawdown/MA alignment/RSI/
    bollinger position/trend score). Never writes the ledger or places orders.
    """

    __tablename__ = "symbol_analytics_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    metrics_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False, default="mock")
    # Phase X: optional benchmark-derived analytics (nullable; compatible with older rows).
    benchmark_symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    alpha_annualized: Mapped[float | None] = mapped_column(Float, nullable=True)
    correlation_to_benchmark: Mapped[float | None] = mapped_column(Float, nullable=True)
    benchmark_window_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        UniqueConstraint("symbol", "as_of_date", name="uq_symbol_analytics_snapshots_symbol_date"),
        Index("ix_symbol_analytics_snapshots_symbol_date", "symbol", "as_of_date"),
    )


class AlertCooldown(Base):
    """Phase X: PostgreSQL-backed alert cooldown rows (AlertCooldownStore DB backend).

    One row per cooldown key with an absolute expiry; ``try_acquire`` atomically refreshes only
    when the existing row has expired. Never writes the ledger or places orders.
    """

    __tablename__ = "alert_cooldowns"

    alert_key: Mapped[str] = mapped_column(String(191), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (Index("ix_alert_cooldowns_expires_at", "expires_at"),)


class SystemRuntimeEvent(Base):
    """Phase Y: lightweight runtime/diagnostics event log (never blocks business requests)."""

    __tablename__ = "system_runtime_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="app")
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_system_runtime_events_event_type_created_at", "event_type", "created_at"),
        Index("ix_system_runtime_events_severity_created_at", "severity", "created_at"),
    )


class UserNotificationChannel(Base):
    """v0.23.0: per-user encrypted push channel configuration (never stores plaintext secrets)."""

    __tablename__ = "user_notification_channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(32), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    config_encrypted: Mapped[str] = mapped_column(Text, nullable=False, default="")
    masked_hint: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "channel_type", name="uq_user_notification_channels_user_channel"
        ),
        Index("ix_user_notification_channels_user_id", "user_id"),
    )


class UserApiCredential(Base):
    """v0.23.0: per-user encrypted external API credential."""

    __tablename__ = "user_api_credentials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    service_key: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    base_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    model_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    secret_encrypted: Mapped[str] = mapped_column(Text, nullable=False, default="")
    masked_hint: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("user_id", "service_key", name="uq_user_api_credentials_user_service"),
        Index("ix_user_api_credentials_user_id", "user_id"),
    )


class UserPreference(Base):
    """v0.23.0: per-user non-sensitive preference JSON."""

    __tablename__ = "user_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    pref_key: Mapped[str] = mapped_column(String(64), nullable=False)
    value_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("user_id", "pref_key", name="uq_user_preferences_user_pref"),
        Index("ix_user_preferences_user_id", "user_id"),
    )
