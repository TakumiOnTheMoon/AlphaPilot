"""S01: Default Deny guest access audit (public read-only allowlist enforced in CI).

Every route in the FastAPI app must either be in ``PUBLIC_ALLOWLIST`` or declare an
authentication dependency (``require_auth`` / ``require_authenticated_user``). Any new
route added without auth fails CI immediately.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest
from fastapi.routing import APIRoute

# Strictly allowlisted anonymous routes: minimal liveness probes + auth login endpoints.
# No configuration, version, sync, export, compute, push or settings detail is exposed.
PUBLIC_ALLOWLIST: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/health"),
        ("GET", "/health/live"),
        ("GET", "/api/v1/health"),
        ("GET", "/api/v1/health/live"),
        ("POST", "/api/v1/auth/login"),
        ("POST", "/api/v1/auth/logout"),
        ("GET", "/api/v1/auth/me"),
        ("POST", "/api/v1/auth/2fa/verify-login"),
        ("POST", "/api/v1/auth/passkey/login/options"),
        ("POST", "/api/v1/auth/passkey/login/verify"),
    }
)
AUTH_DEP_NAMES = frozenset({"require_auth", "require_authenticated_user"})
PATH_PARAM_VALUES = {"trade_date": "2025-01-01"}
HTTP_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE"})


def _iter_routes(routes: list, prefix: str = "") -> Iterator[tuple[str, str, APIRoute]]:
    for route in routes:
        if isinstance(route, APIRoute):
            for method in sorted(route.methods or []):
                if method in HTTP_METHODS:
                    yield method, prefix + route.path, route
        elif type(route).__name__ == "_IncludedRouter":
            yield from _iter_routes(
                route.original_router.routes, prefix + route.include_context.prefix
            )


def _auth_deps(route: APIRoute) -> set[str]:
    found: set[str] = set()

    def walk(dependant) -> None:
        for dep in dependant.dependencies:
            found.add(getattr(dep.call, "__name__", ""))
            walk(dep)

    walk(route.dependant)
    return found & AUTH_DEP_NAMES


def _all_routes() -> list[tuple[str, str, APIRoute]]:
    from app.main import app

    return list(_iter_routes(app.routes))


def _concrete_path(path: str) -> str:
    return re.sub(
        r"\{([^}]+)\}",
        lambda m: PATH_PARAM_VALUES.get(m.group(1), "1"),
        path,
    )


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_SECRET_KEY", "phase-u-auth-test-secret-123456")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("AUTH_SECRET_KEY", raising=False)
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    get_settings.cache_clear()


def test_every_route_is_allowlisted_or_auth_protected():
    """Default Deny: no route may silently bypass authentication."""
    routes = _all_routes()
    assert len(routes) >= 150
    leaks = []
    for method, path, route in routes:
        if (method, path) in PUBLIC_ALLOWLIST:
            continue
        if not _auth_deps(route):
            leaks.append(f"{method} {path}")
    assert not leaks, "未接入鉴权的路由: " + ", ".join(leaks)
    assert all(
        method == "GET" or path.startswith("/api/v1/auth/") for method, path in PUBLIC_ALLOWLIST
    )


PROTECTED_CASES = sorted(
    {(method, path) for method, path, _ in _all_routes() if (method, path) not in PUBLIC_ALLOWLIST}
)


@pytest.mark.parametrize(("method", "path"), PROTECTED_CASES)
def test_anonymous_non_allowlist_routes_return_401(monkeypatch, method, path):
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    kwargs = {"json": {}} if method in ("POST", "PUT", "PATCH") else {}
    resp = client.request(method, _concrete_path(path), **kwargs)
    assert resp.status_code == 401, f"{method} {path} -> {resp.status_code} {resp.text}"
    assert resp.json()["detail"]["error"]["code"] == "unauthorized"


def test_public_allowlist_endpoints_remain_accessible():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    for method, path in sorted(PUBLIC_ALLOWLIST):
        kwargs = {"json": {}} if method == "POST" else {}
        resp = client.request(method, path, **kwargs)
        if path.startswith("/api/v1/auth/"):
            assert resp.status_code in (200, 400, 401, 422)
            if resp.status_code == 401:
                assert resp.json()["detail"]["error"]["code"] != "unauthorized"
        else:
            assert resp.status_code == 200, f"{method} {path} -> {resp.status_code} {resp.text}"
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health").json() == {"status": "ok"}
    assert "app" not in client.get("/api/v1/health").json()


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


def _all_routes() -> list[tuple[str, str, APIRoute]]:
    from app.main import app

    return list(_iter_routes(app.routes))


def _concrete_path(path: str) -> str:
    return re.sub(
        r"\{([^}]+)\}",
        lambda m: PATH_PARAM_VALUES.get(m.group(1), "1"),
        path,
    )
