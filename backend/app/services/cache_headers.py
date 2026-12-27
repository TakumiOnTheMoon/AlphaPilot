"""A06: standardized Cache-Control headers for read-only vs sensitive/dynamic endpoints.

Pure policy helpers + a thin response applier used by the HTTP middleware. Error responses
never receive ``private, max-age=15``; CSV exports, dry-run previews and health probes are
explicitly marked ``no-store``.
"""

from __future__ import annotations

import re

from fastapi import Response

CACHE_READONLY_VALUE = "private, max-age=15"
NO_STORE_VALUE = "no-store"

READONLY_CACHE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^/api/v1/system/diagnostics/config$"),
    re.compile(r"^/api/v1/research/analytics/leaderboard$"),
    re.compile(r"^/api/v1/research/[^/]+/analytics/diff$"),
    re.compile(r"^/api/v1/research/[^/]+/signals/latest$"),
)

NO_STORE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\.csv$"),
    re.compile(r"^/api/v1/research/signals/matrix/export\.csv$"),
    re.compile(r"^/api/v1/research/correlation/matrix/export\.csv$"),
    re.compile(r"^/api/v1/backtest/report/export\.md$"),
    re.compile(r"^/api/v1/research/factors/export\.csv$"),
    re.compile(r"^/api/v1/portfolio/backtest$"),
    re.compile(r"^/api/v1/portfolio/walk-forward$"),
    re.compile(r"^/api/v1/portfolio/stress-test$"),
    re.compile(r"^/api/v1/portfolio/report/export\.md$"),
    re.compile(r"^/api/v1/portfolio/rebalance/export\.csv$"),
    re.compile(r"^/api/v1/portfolio/rebalance/plan$"),
    re.compile(r"^/api/v1/portfolio/rebalance/plan/export\.csv$"),
    re.compile(r"^/api/v1/research/regime/analyze$"),
    re.compile(r"^/api/v1/portfolio/correlation-risk$"),
    re.compile(r"^/api/v1/alerts/sentinel/evaluate$"),
    re.compile(r"^/api/v1/portfolio/sensitivity$"),
    re.compile(r"^/api/v1/portfolio/sensitivity/export\.csv$"),
    re.compile(r"^/api/v1/reports/periodic/preview$"),
    re.compile(r"^/api/v1/reports/periodic/export\.md$"),
    re.compile(r"^/api/v1/portfolio/black-litterman$"),
    re.compile(r"^/api/v1/portfolio/monte-carlo$"),
    re.compile(r"^/api/v1/portfolio/compare$"),
    re.compile(r"^/api/v1/research/factors/ic$"),
    re.compile(r"^/api/v1/settings/"),
    re.compile(r"^/api/v1/research/alerts/dry-run$"),
    re.compile(r"^/health"),
    re.compile(r"^/ready$"),
)


def resolve_cache_control(method: str, path: str, status_code: int) -> str | None:
    """Return the Cache-Control value to apply, or ``None`` to leave headers untouched."""
    if any(pattern.search(path) for pattern in NO_STORE_PATTERNS):
        return NO_STORE_VALUE
    if method.upper() != "GET" or status_code != 200:
        return None
    if any(pattern.match(path) for pattern in READONLY_CACHE_PATTERNS):
        return CACHE_READONLY_VALUE
    return None


def apply_cache_headers(response: Response, *, method: str, path: str) -> None:
    """Apply the resolved Cache-Control header to an outgoing response."""
    value = resolve_cache_control(method, path, response.status_code)
    if value is not None:
        response.headers["Cache-Control"] = value
