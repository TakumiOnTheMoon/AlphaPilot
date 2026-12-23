"""Application configuration via environment variables (pydantic-settings v2)."""

from __future__ import annotations

from functools import lru_cache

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

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def is_mock_provider(self) -> bool:
        return self.market_data_provider == "mock"


@lru_cache
def get_settings() -> Settings:
    return Settings()
