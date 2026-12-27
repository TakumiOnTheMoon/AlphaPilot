"""Phase U Stage 1: route auth coverage audit under AUTH_REQUIRED=true / false."""

from __future__ import annotations

import pytest

PROTECTED_EXPECTED = [
    ("GET", "/api/v1/market/overview"),
    ("GET", "/api/v1/market/search?q=600"),
    ("GET", "/api/v1/securities"),
    ("GET", "/api/v1/securities/1"),
    ("GET", "/api/v1/securities/1/bars"),
    ("GET", "/api/v1/securities/1/chart-data"),
    ("GET", "/api/v1/data-health"),
    ("GET", "/api/v1/watchlists"),
    ("POST", "/api/v1/watchlists/items"),
    ("GET", "/api/v1/market/screener"),
    ("POST", "/api/v1/market/screener/score"),
    ("GET", "/api/v1/market/screener/presets"),
    ("POST", "/api/v1/backtest/runs"),
    ("GET", "/api/v1/backtest/runs"),
    ("GET", "/api/v1/backtest/runs/compare?ids=1,2"),
    ("GET", "/api/v1/backtest/runs/1"),
    ("POST", "/api/v1/backtest/portfolio-run"),
    ("POST", "/api/v1/backtest/grid-search"),
    ("POST", "/api/v1/backtest/walk-forward"),
    ("POST", "/api/v1/backtest/monte-carlo"),
    ("GET", "/api/v1/backtest/presets"),
    ("POST", "/api/v1/backtest/presets"),
    ("GET", "/api/v1/accounts"),
    ("POST", "/api/v1/accounts"),
    ("GET", "/api/v1/ledger/transactions"),
    ("POST", "/api/v1/ledger/transactions"),
    ("GET", "/api/v1/portfolio/positions"),
    ("GET", "/api/v1/portfolio/attribution"),
    ("GET", "/api/v1/portfolio/journal-stats"),
    ("GET", "/api/v1/portfolio/risk-report"),
    ("GET", "/api/v1/portfolio/reconciliation-report"),
    ("GET", "/api/v1/portfolio/accounts"),
    ("GET", "/api/v1/portfolio/summary"),
    ("GET", "/api/v1/portfolio/correlation"),
    ("POST", "/api/v1/market/correlation"),
    ("POST", "/api/v1/portfolio/import/preview"),
    ("GET", "/api/v1/alerts/rules"),
    ("GET", "/api/v1/alerts/events"),
    ("GET", "/api/v1/digest/list"),
    ("GET", "/api/v1/system/data-source"),
    ("GET", "/api/v1/system/sync-status"),
    ("GET", "/api/v1/system/sync-runs"),
    ("POST", "/api/v1/system/auto-sync/run"),
    ("GET", "/api/v1/system/notification-status"),
    ("POST", "/api/v1/system/notification-test"),
    ("GET", "/api/v1/auth/audit-logs"),
    ("GET", "/api/v1/auth/sessions"),
    ("DELETE", "/api/v1/auth/sessions/1"),
    ("POST", "/api/v1/auth/sessions/revoke-others"),
    ("GET", "/api/v1/export/ledger.csv"),
    ("GET", "/api/v1/export/watchlist.csv"),
    ("GET", "/api/v1/export/backtest/1.csv"),
    ("GET", "/api/v1/portfolio/trade-review"),
    ("GET", "/api/v1/system/data-health"),
    ("GET", "/api/v1/mcp/tools"),
    ("POST", "/api/v1/mcp/rpc"),
    ("POST", "/api/v1/ai/brief"),
    ("GET", "/api/v1/ai/notes"),
    ("GET", "/api/v1/market/quotes/latest"),
    ("GET", "/api/v1/market/quotes/stream"),
    ("GET", "/api/v1/research/analytics/leaderboard/export.csv"),
    ("GET", "/api/v1/research/1/signals/latest"),
    ("POST", "/api/v1/research/signals/matrix"),
    ("POST", "/api/v1/research/signals/matrix/export.csv"),
    ("POST", "/api/v1/research/correlation/matrix"),
    ("POST", "/api/v1/research/correlation/matrix/export.csv"),
    ("POST", "/api/v1/backtest/blend-strategies"),
    ("POST", "/api/v1/backtest/report/export.md"),
    ("POST", "/api/v1/backtest/blend-strategies/attribution"),
    ("POST", "/api/v1/research/digest/preview"),
    ("POST", "/api/v1/research/factors/score"),
    ("POST", "/api/v1/research/factors/validate"),
    ("POST", "/api/v1/research/factors/export.csv"),
    ("POST", "/api/v1/portfolio/backtest"),
    ("POST", "/api/v1/portfolio/walk-forward"),
    ("POST", "/api/v1/portfolio/stress-test"),
    ("POST", "/api/v1/portfolio/report/export.md"),
    ("POST", "/api/v1/portfolio/rebalance/export.csv"),
    ("POST", "/api/v1/portfolio/rebalance/plan"),
    ("POST", "/api/v1/portfolio/rebalance/plan/export.csv"),
    ("POST", "/api/v1/research/regime/analyze"),
    ("POST", "/api/v1/portfolio/correlation-risk"),
    ("GET", "/api/v1/notifications/channels"),
    ("POST", "/api/v1/notifications/test"),
    ("POST", "/api/v1/notifications/dispatch"),
    ("POST", "/api/v1/alerts/sentinel/evaluate"),
    ("POST", "/api/v1/portfolio/sensitivity"),
    ("POST", "/api/v1/portfolio/sensitivity/export.csv"),
    ("POST", "/api/v1/reports/periodic/preview"),
    ("POST", "/api/v1/reports/periodic/export.md"),
    ("POST", "/api/v1/portfolio/black-litterman"),
    ("POST", "/api/v1/portfolio/monte-carlo"),
    ("POST", "/api/v1/portfolio/compare"),
    ("POST", "/api/v1/research/factors/ic"),
    ("GET", "/api/v1/settings/channels"),
    ("PUT", "/api/v1/settings/channels/feishu"),
    ("DELETE", "/api/v1/settings/channels/feishu"),
    ("POST", "/api/v1/settings/channels/feishu/test"),
    ("GET", "/api/v1/settings/api-keys"),
    ("PUT", "/api/v1/settings/api-keys/llm_assistant"),
    ("DELETE", "/api/v1/settings/api-keys/llm_assistant"),
    ("POST", "/api/v1/settings/api-keys/llm_assistant/test"),
    ("GET", "/api/v1/settings/preferences"),
    ("PUT", "/api/v1/settings/preferences/trading_defaults"),
    ("GET", "/api/v1/settings/preferences/export"),
    ("GET", "/api/v1/settings/overview"),
]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    get_settings.cache_clear()


@pytest.mark.parametrize(("method", "path"), PROTECTED_EXPECTED)
def test_business_routes_require_login_when_auth_required(monkeypatch, method, path):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_SECRET_KEY", "phase-u-auth-test-secret-123456")
    get_settings.cache_clear()
    client = TestClient(app)
    kwargs = {"json": {}} if method == "POST" else {}
    resp = client.request(method, path, **kwargs)
    assert resp.status_code == 401, f"{method} {path} -> {resp.status_code} {resp.text}"
    assert resp.json()["detail"]["error"]["code"] == "unauthorized"


def test_whitelist_endpoints_remain_accessible(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import app

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_SECRET_KEY", "phase-u-auth-test-secret-123456")
    get_settings.cache_clear()
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/health").status_code == 200
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["auth_required"] is True
    assert me.json()["authenticated"] is False
    options = client.post("/api/v1/auth/passkey/login/options", json={})
    assert options.status_code == 200
    r2 = client.post(
        "/api/v1/auth/2fa/verify-login",
        json={"mfa_challenge_token": "bad", "code": "000000"},
    )
    assert r2.status_code == 401
    assert r2.json()["detail"]["error"]["code"] != "unauthorized"
    # Ingest keeps its own X-Ingest-Token gate (not session gated).
    ingest = client.post("/api/v1/market/quotes/ingest", json={"quotes": []})
    assert ingest.status_code in (403, 422)
    detail = ingest.json().get("detail", {})
    err = detail.get("error", {}) if isinstance(detail, dict) else {}
    assert err.get("code") != "unauthorized"


def test_auth_required_false_keeps_local_baseline_open(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import app

    monkeypatch.setenv("AUTH_REQUIRED", "false")
    get_settings.cache_clear()
    client = TestClient(app)
    assert client.get("/api/v1/backtest/strategies").status_code == 200
    quotes = client.get("/api/v1/market/quotes/latest")
    assert quotes.status_code == 200
    assert quotes.json()["mode"] == "disabled"
