"""Phase U Stage 3: DB-free auth session helpers + token sid tests."""

from __future__ import annotations

from datetime import UTC, datetime

from app.domain.auth import sign_token, verify_token
from app.services.auth_sessions import simplify_user_agent

SECRET = "phase-u-session-secret-1234567890"


def test_sign_and_verify_token_with_session_id():
    token = sign_token(
        user_id=5,
        username="admin",
        role="admin",
        secret=SECRET,
        session_id="sid-abc123",
    )
    payload = verify_token(token, secret=SECRET, purpose="session")
    assert payload.session_id == "sid-abc123"
    legacy = sign_token(user_id=5, username="admin", role="admin", secret=SECRET)
    assert verify_token(legacy, secret=SECRET).session_id is None


def test_simplify_user_agent_labels():
    assert simplify_user_agent(None) == "未知设备"
    assert simplify_user_agent("curl/8.0") == "curl · 未知系统"
    assert (
        simplify_user_agent(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
        )
        == "Chrome · macOS"
    )
    assert (
        simplify_user_agent(
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1 "
            "Version/18.0 Mobile/15E148 Safari/604.1"
        )
        == "Safari · iOS"
    )
    assert (
        simplify_user_agent(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "Chrome/131.0 Safari/537.36 Edg/131.0"
        )
        == "Edge · Windows"
    )
    assert simplify_user_agent("python-httpx/0.27") == "Python/Test · 未知系统"


def test_client_metadata_uses_forwarded_ip():
    from starlette.requests import Request

    from app.services.auth_sessions import client_ip_and_agent

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [
            (b"x-forwarded-for", b"203.0.113.9, 10.0.0.1"),
            (b"user-agent", b"curl/8.0"),
        ],
        "client": ("127.0.0.1", 1234),
    }
    request = Request(scope)
    ip, ua = client_ip_and_agent(request)
    assert ip == "203.0.113.9"
    assert ua == "curl/8.0"
    assert client_ip_and_agent(None) == (None, None)


def test_session_token_roundtrip_with_now():
    now = datetime(2026, 12, 24, 8, 0, tzinfo=UTC)
    token = sign_token(
        user_id=1,
        username="admin",
        role="admin",
        secret=SECRET,
        session_id="abc",
        now=now,
    )
    payload = verify_token(token, secret=SECRET, now=now)
    assert payload.user_id == 1 and payload.session_id == "abc"
