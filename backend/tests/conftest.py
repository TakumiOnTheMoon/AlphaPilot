"""Pytest fixtures. Unit tests use in-memory/Mock; PG integration is CI-only."""

from __future__ import annotations

import pytest


@pytest.fixture
def fresh_settings(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("ENVIRONMENT", "test")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()
