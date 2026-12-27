"""Application configuration via environment variables (pydantic-settings v2)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment (and .env.local if present)."""

    model_config = SettingsConfigDict(
        env_file=(".env.local", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AlphaPilot"
    app_version: str = "0.13.0"
    environment: str = Field(default="development")
    api_prefix: str = "/api/v1"

    # PostgreSQL (ADR-0003). Must be a postgresql URL for real usage.
    database_url: str = Field(
        default="postgresql+psycopg://alphapilot:alphapilot@localhost:5432/alphapilot"
    )

    # Default exchange timezone for A-share trading calendar (ADR-0004).
    timezone: str = "Asia/Shanghai"

    # Scheduler (ADR-0007)
    scheduler_enabled: bool = False
    scheduler_timezone: str = "Asia/Shanghai"

    # Provider governance defaults (ADR-0006)
    market_data_provider: str = Field(default="mock", pattern="^(mock|akshare)$")
    provider_timeout_seconds: float = 10.0
    provider_max_retries: int = 3
    provider_rate_limit_per_second: float = 5.0

    # AKShare opt-in real data sync (Phase K; personal research / non-commercial only).
    # Off by default: no install, no scheduling, no network requests unless explicitly enabled.
    akshare_sync_enabled: bool = False
    # Cron in the scheduler timezone (default 16:30 Asia/Shanghai, Mon-Fri after A-share close).
    akshare_sync_cron: str = "30 16 * * 1-5"
    akshare_request_interval_sec: float = 2.0
    akshare_retry_backoff_sec: float = 1.0
    akshare_adjust: str = Field(default="none", pattern="^(none|qfq|hfq)$")
    akshare_sync_lookback_days: int = 30
    akshare_sync_cooldown_sec: int = 60
    akshare_sync_indices: str = "000001.SH,000300.SH,399006.SZ"
    akshare_sync_timeout_seconds: float = 120.0
    akshare_backfill_timeout_seconds: float = 300.0

    # Phase U: optional Telegram push notifications (off by default, zero network in CI).
    notify_telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    alert_notify_cooldown_minutes: int = Field(default=30, ge=0, le=1440)

    # Phase T: unattended post-close sync pipeline (APScheduler + advisory lock + audit).
    auto_sync_enabled: bool = False
    auto_sync_timezone: str = "Asia/Shanghai"
    auto_sync_cron_hour: int = Field(default=15, ge=0, le=23)
    auto_sync_cron_minute: int = Field(default=35, ge=0, le=59)
    auto_sync_retry_max: int = Field(default=2, ge=0, le=5)

    # F01: optional post-sync lightweight data-quality audit hook (only when auto_sync_enabled).
    auto_sync_quality_audit_enabled: bool = False

    # A09: optional daily watchlist digest Telegram push at sync end (default off, 1/day).
    watchlist_digest_telegram_enabled: bool = False

    # F24: optional post-sync sentinel alert evaluation + multi-channel dispatch (default off).
    alert_rules_auto_dispatch_enabled: bool = False

    # A04: optional in-process rate limiter for heavy endpoints (default off = zero overhead).
    rate_limit_enabled: bool = False

    # v0.23.0: master key for per-user encrypted settings secrets (default empty = writes disabled).
    settings_encryption_key: str = ""

    # A15: optional multi-channel push adapters (all off by default; zero network in CI).
    notify_feishu_enabled: bool = False
    feishu_webhook_url: str = ""
    feishu_webhook_secret: str = ""
    notify_dingtalk_enabled: bool = False
    dingtalk_webhook_url: str = ""
    dingtalk_webhook_secret: str = ""
    notify_wecom_enabled: bool = False
    wecom_webhook_url: str = ""
    notify_discord_enabled: bool = False
    discord_webhook_url: str = ""
    notify_slack_enabled: bool = False
    slack_webhook_url: str = ""
    notify_webhook_enabled: bool = False
    notify_webhook_url: str = ""
    notify_webhook_secret: str = ""

    # Phase T: dual-mode realtime quotes (disabled by default for CI / local Mock baseline).
    realtime_quotes_mode: Literal["disabled", "direct", "ingest"] = "disabled"
    realtime_poll_interval_seconds: int = Field(default=5, ge=1, le=300)
    quotes_ingest_token: str = ""

    # Phase X: alert cooldown store backend (memory default; db = PostgreSQL-persisted).
    alert_cooldown_backend: Literal["memory", "db"] = "memory"

    # Phase Y: slow request logging threshold in ms (0 = disabled, zero overhead).
    request_log_slow_ms: int = Field(default=0, ge=0, le=600000)

    # Phase L: risk-adjusted backtest ratio annual risk-free rate (default 2.0%).
    backtest_risk_free_rate: float = Field(default=0.02, ge=0, le=0.2)

    # Phase N: optional free fallback provider (BaoStock; opt-in, default none = no fallback).
    market_data_fallback_provider: str = Field(default="none", pattern="^(none|baostock)$")
    baostock_request_interval_sec: float = 1.0

    # Phase N: login auth + permission isolation (default off to keep CI/local baseline).
    auth_required: bool = False
    auth_secret_key: str = ""
    auth_cookie_name: str = "alphapilot_session"
    auth_cookie_secure: bool = False
    auth_token_expire_hours: float = Field(default=12.0, gt=0, le=720)
    # Phase O: optional TOTP 2FA (challenge token TTL + otpauth issuer).
    mfa_challenge_ttl_seconds: int = Field(default=300, ge=60, le=1800)
    totp_issuer: str = "AlphaPilot"
    # Phase O: passkey / WebAuthn relying party (prod: WEBAUTHN_RP_ID=alpha.takumionthemoon.top,
    # WEBAUTHN_ORIGIN=https://alpha.takumionthemoon.top; local default works on localhost:3000).
    webauthn_rp_id: str = "localhost"
    webauthn_rp_name: str = "AlphaPilot"
    webauthn_origin: str = (
        "http://localhost:3000,http://127.0.0.1:3000,https://alpha.takumionthemoon.top"
    )
    webauthn_challenge_ttl_seconds: int = Field(default=300, ge=60, le=1800)

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def baostock_fallback_active(self) -> bool:
        """Fallback pulls only run when explicitly configured (never by default)."""
        return self.market_data_fallback_provider == "baostock"

    @property
    def is_mock_provider(self) -> bool:
        return self.market_data_provider == "mock"

    @property
    def akshare_sync_active(self) -> bool:
        """Scheduled sync only runs when both the provider and the sync gate are enabled."""
        return not self.is_mock_provider and self.akshare_sync_enabled


@lru_cache
def get_settings() -> Settings:
    return Settings()
