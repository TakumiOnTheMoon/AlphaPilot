"""DB-free unit tests for Phase O TOTP, recovery codes, secret encryption, token purpose."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.auth import TokenError, sign_token, verify_token
from app.domain.totp import (
    RECOVERY_CODE_COUNT,
    TotpSecretError,
    build_otpauth_uri,
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_recovery_codes,
    generate_totp_secret,
    hash_recovery_codes,
    normalize_recovery_code,
    totp_at,
    totp_now,
    verify_and_consume_recovery_code,
    verify_totp,
)

# RFC 6238 Appendix B SHA1 seed (ASCII "12345678901234567890") in base32.
RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
RFC_VECTORS = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
    (20000000000, "65353130"),
]
SECRET_KEY = "unit-test-auth-secret-0123456789"


def test_totp_matches_rfc6238_sha1_vectors():
    for timestamp, expected in RFC_VECTORS:
        assert totp_at(RFC_SECRET, timestamp // 30, digits=8) == expected


def test_totp_now_and_verify_with_time():
    secret = generate_totp_secret()
    moment = datetime(2026, 12, 24, 8, 0, 0, tzinfo=UTC)
    code = totp_now(secret, at=moment)
    assert len(code) == 6 and code.isdigit()
    assert verify_totp(secret, code, at=moment) is True
    assert verify_totp(secret, code, at=moment + timedelta(seconds=30)) is True
    assert verify_totp(secret, code, at=moment - timedelta(seconds=30)) is True
    assert verify_totp(secret, code, at=moment + timedelta(seconds=60)) is False


def test_verify_totp_rejects_bad_input():
    secret = generate_totp_secret()
    moment = datetime(2026, 12, 24, 8, 0, 0, tzinfo=UTC)
    assert verify_totp(secret, "", at=moment) is False
    assert verify_totp(secret, "abcdef", at=moment) is False
    assert verify_totp(secret, "12345", at=moment) is False
    assert verify_totp("not-base32!!", "123456", at=moment) is False
    good = totp_now(secret, at=moment)
    assert verify_totp(secret, f" {good[:3]} {good[3:]} ", at=moment) is True


def test_generated_secret_is_base32_and_160bit():
    secret = generate_totp_secret()
    assert secret == secret.upper()
    assert "=" not in secret
    assert len(secret) == 32  # 160 bits / 5 bits per char
    assert generate_totp_secret() != secret


def test_otpauth_uri_format():
    uri = build_otpauth_uri("ABC234", account="admin", issuer="AlphaPilot")
    assert uri.startswith("otpauth://totp/AlphaPilot%3Aadmin?")
    assert "secret=ABC234" in uri
    assert "issuer=AlphaPilot" in uri
    assert "algorithm=SHA1" in uri
    assert "digits=6" in uri
    assert "period=30" in uri


def test_recovery_codes_generate_hash_and_consume_once():
    codes = generate_recovery_codes()
    assert len(codes) == RECOVERY_CODE_COUNT
    assert len(set(codes)) == RECOVERY_CODE_COUNT
    assert all(len(normalize_recovery_code(code)) == 8 for code in codes)

    hashes = hash_recovery_codes(codes)
    assert len(hashes) == len(codes)
    assert all(code not in hashes[0] for code in codes)
    assert all(h.startswith("pbkdf2_sha256$") for h in hashes)

    # Accept dash-less / upper-case input for the first code.
    given = normalize_recovery_code(codes[0]).upper()
    matched, remaining = verify_and_consume_recovery_code(given, hashes)
    assert matched is True
    assert len(remaining) == len(codes) - 1
    # One-time: the same code never works again.
    matched_again, remaining_again = verify_and_consume_recovery_code(codes[0], remaining)
    assert matched_again is False
    assert remaining_again == remaining
    # A different valid code still works.
    matched_other, remaining_other = verify_and_consume_recovery_code(codes[1], remaining)
    assert matched_other is True
    assert len(remaining_other) == len(codes) - 2
    # Unknown / empty codes are rejected.
    assert verify_and_consume_recovery_code("zzzz-zzzz", remaining_other)[0] is False
    assert verify_and_consume_recovery_code("", remaining_other)[0] is False


def test_totp_secret_encrypt_decrypt_roundtrip_and_tamper():
    secret = generate_totp_secret()
    token = encrypt_totp_secret(secret, secret=SECRET_KEY)
    assert secret not in token
    assert decrypt_totp_secret(token, secret=SECRET_KEY) == secret
    assert encrypt_totp_secret(secret, secret=SECRET_KEY) != token  # random nonce

    with pytest.raises(TotpSecretError):
        decrypt_totp_secret(token, secret="another-secret-key-999999")
    parts = token.split(".")
    parts[2] = ("A" if parts[2][0] != "A" else "B") + parts[2][1:]
    with pytest.raises(TotpSecretError):
        decrypt_totp_secret(".".join(parts), secret=SECRET_KEY)
    with pytest.raises(TotpSecretError):
        decrypt_totp_secret("garbage", secret=SECRET_KEY)
    with pytest.raises(TotpSecretError):
        encrypt_totp_secret(secret, secret="")


def test_token_purpose_separates_mfa_challenge_from_session():
    now = datetime(2026, 12, 24, 8, 0, tzinfo=UTC)
    session = sign_token(user_id=1, username="admin", role="admin", secret=SECRET_KEY, now=now)
    mfa = sign_token(
        user_id=1,
        username="admin",
        role="admin",
        secret=SECRET_KEY,
        expires_hours=5 / 60.0,
        purpose="mfa",
        now=now,
    )
    assert verify_token(session, secret=SECRET_KEY, now=now, purpose="session").purpose == "session"
    assert verify_token(mfa, secret=SECRET_KEY, now=now, purpose="mfa").purpose == "mfa"
    with pytest.raises(TokenError):
        verify_token(mfa, secret=SECRET_KEY, now=now, purpose="session")
    with pytest.raises(TokenError):
        verify_token(session, secret=SECRET_KEY, now=now, purpose="mfa")
    # MFA challenge token expires after 5 minutes.
    with pytest.raises(TokenError):
        verify_token(mfa, secret=SECRET_KEY, now=now + timedelta(minutes=6), purpose="mfa")
