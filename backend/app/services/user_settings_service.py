"""v0.23.0: per-user encrypted settings CRUD, validation and redacted DTOs.

Every read/write is scoped to ``user_id``; secrets are stored only via
``secret_crypto.encrypt_secret_payload`` and never returned in plaintext.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.secret_crypto import (
    EncryptionNotConfigured,
    decrypt_secret_payload,
    encrypt_secret_payload,
    is_encryption_configured,
    mask_secret,
)
from app.db.models import UserApiCredential, UserNotificationChannel, UserPreference

CHANNEL_TYPES: tuple[str, ...] = (
    "telegram",
    "feishu",
    "dingtalk",
    "wecom",
    "discord",
    "slack",
    "webhook",
)
CHANNEL_LABELS: dict[str, str] = {
    "telegram": "Telegram",
    "feishu": "飞书 Feishu",
    "dingtalk": "钉钉 DingTalk",
    "wecom": "企业微信 WeCom",
    "discord": "Discord",
    "slack": "Slack",
    "webhook": "通用 Webhook",
}
SERVICE_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{2,63}$")
DEFAULT_API_SERVICES: tuple[str, ...] = ("market_data_primary", "llm_assistant")
PREF_KEYS: tuple[str, ...] = (
    "trading_defaults",
    "alert_rules",
    "digest_schedule",
    "ui_preferences",
    "factor_presets",
)
ALLOCATION_METHODS_ALL = ("equal_weight", "inverse_vol", "min_variance", "erc", "custom_weights")
FACTOR_NAMES_ALL = (
    "trend_score",
    "sharpe",
    "annualized_volatility",
    "max_drawdown",
    "alpha",
    "signal_confluence",
)

DEFAULT_PREFERENCES: dict[str, dict[str, Any]] = {
    "trading_defaults": {
        "initial_capital": 100000,
        "fee_bps": 10,
        "slippage_bps": 5,
        "lot_size": 100,
        "drift_threshold": 0.05,
        "max_weight": 1.0,
        "allocation_method": "equal_weight",
        "benchmark_symbol": "000300.SH",
        "lookback_days": 60,
    },
    "alert_rules": {
        "portfolio_drift_enabled": True,
        "drift_threshold": 0.05,
        "regime_shift_enabled": True,
        "confluence_surge_enabled": True,
        "confluence_min": 4,
        "drawdown_breach_enabled": True,
        "drawdown_threshold": 0.15,
        "cooldown_minutes": 30,
    },
    "digest_schedule": {
        "digest_enabled": False,
        "weekly_enabled": False,
        "monthly_enabled": False,
        "channels": [],
    },
    "ui_preferences": {
        "default_home": "/today",
        "theme": "system",
        "decimal_places": 2,
        "table_density": "comfortable",
    },
    "factor_presets": {
        "weights": {},
        "normalization": "zscore",
    },
}


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _primary_secret(config: dict[str, Any]) -> str:
    for key in ("secret", "webhook_url", "bot_token", "token", "api_key", "chat_id", "key"):
        val = config.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def _channel_dto(
    row: UserNotificationChannel | None, channel_type: str, *, configured: bool = False
) -> dict[str, Any]:
    return {
        "channel": channel_type,
        "label": CHANNEL_LABELS[channel_type],
        "enabled": bool(row.enabled) if row else False,
        "configured": bool(row.config_encrypted) if row else configured,
        "masked_hint": row.masked_hint if row else "",
        "last_tested_at": _iso(row.last_tested_at) if row else None,
        "last_test_ok": row.last_test_ok if row else None,
        "updated_at": _iso(row.updated_at) if row else None,
    }


def _api_dto(row: UserApiCredential | None, service_key: str) -> dict[str, Any]:
    return {
        "service_key": service_key,
        "provider": row.provider if row else "",
        "enabled": bool(row.enabled) if row else False,
        "base_url": row.base_url if row else "",
        "model_name": row.model_name if row else "",
        "configured": bool(row.secret_encrypted) if row else False,
        "masked_hint": row.masked_hint if row else "",
        "last_tested_at": _iso(row.last_tested_at) if row else None,
        "last_test_ok": row.last_test_ok if row else None,
        "updated_at": _iso(row.updated_at) if row else None,
    }


def _validate_preference(pref_key: str, value: dict[str, Any]) -> dict[str, Any]:
    merged = {**DEFAULT_PREFERENCES[pref_key], **value}
    if pref_key == "trading_defaults":
        bounds = {
            "initial_capital": (1000, 1_000_000_000),
            "fee_bps": (0, 500),
            "slippage_bps": (0, 500),
            "lot_size": (1, 100000),
            "drift_threshold": (0, 1),
            "max_weight": (0.05, 1),
            "lookback_days": (2, 500),
        }
        for key, (lo, hi) in bounds.items():
            v = merged[key]
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not (lo <= v <= hi):
                raise ValueError(f"{key} 必须在 {lo}~{hi} 之间")
        merged["lot_size"] = int(merged["lot_size"])
        if merged["allocation_method"] not in ALLOCATION_METHODS_ALL:
            raise ValueError("不支持的默认优化器")
        if not isinstance(merged["benchmark_symbol"], str) or len(merged["benchmark_symbol"]) > 32:
            raise ValueError("基准指数代码不合法")
    elif pref_key == "alert_rules":
        for key in (
            "portfolio_drift_enabled",
            "regime_shift_enabled",
            "confluence_surge_enabled",
            "drawdown_breach_enabled",
        ):
            if not isinstance(merged[key], bool):
                raise ValueError(f"{key} 必须为布尔值")
        for key, (lo, hi) in {
            "drift_threshold": (0.001, 1),
            "drawdown_threshold": (0.001, 1),
            "confluence_min": (1, 5),
            "cooldown_minutes": (0, 1440),
        }.items():
            v = merged[key]
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not (lo <= v <= hi):
                raise ValueError(f"{key} 必须在 {lo}~{hi} 之间")
        merged["confluence_min"] = int(merged["confluence_min"])
        merged["cooldown_minutes"] = int(merged["cooldown_minutes"])
    elif pref_key == "digest_schedule":
        for key in ("digest_enabled", "weekly_enabled", "monthly_enabled"):
            if not isinstance(merged[key], bool):
                raise ValueError(f"{key} 必须为布尔值")
        channels = merged["channels"]
        if not isinstance(channels, list) or any(c not in CHANNEL_TYPES for c in channels):
            raise ValueError("推送渠道列表不合法")
    elif pref_key == "ui_preferences":
        if merged["default_home"] not in ("/today", "/", "/portfolio", "/screener", "/watchlist"):
            raise ValueError("默认首页不合法")
        if merged["theme"] not in ("system", "light", "dark"):
            raise ValueError("主题模式不合法")
        if not isinstance(merged["decimal_places"], int) or not (
            0 <= merged["decimal_places"] <= 4
        ):
            raise ValueError("小数位必须在 0~4 之间")
        if merged["table_density"] not in ("comfortable", "compact"):
            raise ValueError("表格密度不合法")
    elif pref_key == "factor_presets":
        if merged["normalization"] not in ("zscore", "minmax"):
            raise ValueError("标准化方式不合法")
        weights = merged["weights"]
        if not isinstance(weights, dict):
            raise ValueError("因子权重必须为对象")
        for k, v in weights.items():
            if (
                k not in FACTOR_NAMES_ALL
                or not isinstance(v, (int, float))
                or isinstance(v, bool)
                or not (0 <= v <= 10)
            ):
                raise ValueError(f"因子权重 {k} 不合法")
    return merged


def _get_channel_row(
    db: Session, user_id: int, channel_type: str
) -> UserNotificationChannel | None:
    return db.scalars(
        select(UserNotificationChannel).where(
            UserNotificationChannel.user_id == user_id,
            UserNotificationChannel.channel_type == channel_type,
        )
    ).first()


def get_channels(db: Session, user_id: int) -> list[dict[str, Any]]:
    rows = {
        r.channel_type: r
        for r in db.scalars(
            select(UserNotificationChannel).where(UserNotificationChannel.user_id == user_id)
        ).all()
    }
    return [_channel_dto(rows.get(ch), ch) for ch in CHANNEL_TYPES]


def upsert_channel(
    db: Session,
    user_id: int,
    channel_type: str,
    *,
    enabled: bool | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if channel_type not in CHANNEL_TYPES:
        raise ValueError("未知推送渠道")
    row = _get_channel_row(db, user_id, channel_type)
    if config is not None:
        if not is_encryption_configured():
            raise EncryptionNotConfigured("未配置 SETTINGS_ENCRYPTION_KEY，无法保存推送凭证")
        clean = {
            str(k): str(v).strip() for k, v in config.items() if v is not None and str(v).strip()
        }
        encrypted = encrypt_secret_payload(clean) if clean else ""
        hint = mask_secret(_primary_secret(clean))
    else:
        # Leave empty: preserve previously stored encrypted secret (never wipe on enabled-only update).
        encrypted = row.config_encrypted if row else ""
        hint = row.masked_hint if row else ""
    if row is None:
        row = UserNotificationChannel(
            user_id=user_id,
            channel_type=channel_type,
            enabled=bool(enabled),
            config_encrypted=encrypted,
            masked_hint=hint,
        )
        db.add(row)
    else:
        if enabled is not None:
            row.enabled = bool(enabled)
        row.config_encrypted = encrypted
        row.masked_hint = hint
    db.commit()
    db.refresh(row)
    return _channel_dto(row, channel_type)


def delete_channel(db: Session, user_id: int, channel_type: str) -> bool:
    row = _get_channel_row(db, user_id, channel_type)

    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def _get_api_row(db: Session, user_id: int, service_key: str) -> UserApiCredential | None:
    return db.scalars(
        select(UserApiCredential).where(
            UserApiCredential.user_id == user_id,
            UserApiCredential.service_key == service_key,
        )
    ).first()


def get_api_credentials(db: Session, user_id: int) -> list[dict[str, Any]]:
    rows = {
        r.service_key: r
        for r in db.scalars(
            select(UserApiCredential).where(UserApiCredential.user_id == user_id)
        ).all()
    }
    return [_api_dto(rows.get(k), k) for k in DEFAULT_API_SERVICES] + [
        _api_dto(r, r.service_key)
        for r in rows.values()
        if r.service_key not in DEFAULT_API_SERVICES
    ]


def upsert_api_credential(
    db: Session,
    user_id: int,
    service_key: str,
    *,
    enabled: bool | None = None,
    provider: str | None = None,
    base_url: str | None = None,
    model_name: str | None = None,
    secret: str | None = None,
) -> dict[str, Any]:
    if not SERVICE_KEY_PATTERN.match(service_key):
        raise ValueError("服务标识不合法（仅小写字母/数字/下划线，3~64 字符）")
    row = _get_api_row(db, user_id, service_key)
    if secret is not None and secret.strip():
        if not is_encryption_configured():
            raise EncryptionNotConfigured("未配置 SETTINGS_ENCRYPTION_KEY，无法保存 API 密钥")
        encrypted = encrypt_secret_payload({"api_key": secret.strip()})
        hint = mask_secret(secret.strip())
    else:
        encrypted = row.secret_encrypted if row else ""
        hint = row.masked_hint if row else ""
    if row is None:
        row = UserApiCredential(
            user_id=user_id,
            service_key=service_key,
            provider=(provider or "")[:64],
            enabled=bool(enabled),
            base_url=(base_url or "")[:512],
            model_name=(model_name or "")[:128],
            secret_encrypted=encrypted,
            masked_hint=hint,
        )
        db.add(row)
    else:
        if enabled is not None:
            row.enabled = bool(enabled)
        if provider is not None:
            row.provider = provider[:64]
        if base_url is not None:
            row.base_url = base_url[:512]
        if model_name is not None:
            row.model_name = model_name[:128]
        row.secret_encrypted = encrypted
        row.masked_hint = hint
    db.commit()
    db.refresh(row)
    return _api_dto(row, service_key)


def delete_api_credential(db: Session, user_id: int, service_key: str) -> bool:
    row = _get_api_row(db, user_id, service_key)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def mark_api_credential_test(db: Session, user_id: int, service_key: str, ok: bool) -> None:
    row = _get_api_row(db, user_id, service_key)
    if row is None:
        return
    row.last_tested_at = datetime.now(UTC)
    row.last_test_ok = bool(ok)
    db.commit()


def get_preferences(db: Session, user_id: int) -> dict[str, dict[str, Any]]:
    rows = {
        r.pref_key: r.value_json
        for r in db.scalars(select(UserPreference).where(UserPreference.user_id == user_id)).all()
    }
    return {key: _validate_preference(key, rows.get(key) or {}) for key in PREF_KEYS}


def upsert_preference(
    db: Session, user_id: int, pref_key: str, value: dict[str, Any]
) -> dict[str, Any]:
    if pref_key not in PREF_KEYS:
        raise ValueError("未知偏好分组")
    if not isinstance(value, dict):
        raise ValueError("偏好值必须为 JSON 对象")
    clean = _validate_preference(pref_key, value)
    row = db.scalars(
        select(UserPreference).where(
            UserPreference.user_id == user_id, UserPreference.pref_key == pref_key
        )
    ).first()
    if row is None:
        row = UserPreference(user_id=user_id, pref_key=pref_key, value_json=clean)
        db.add(row)
    else:
        row.value_json = clean
    db.commit()
    db.refresh(row)
    return row.value_json


def get_overview(db: Session, user_id: int) -> dict[str, Any]:
    channels = get_channels(db, user_id)
    apis = get_api_credentials(db, user_id)
    prefs = get_preferences(db, user_id)
    return {
        "user_id": user_id,
        "encryption_ready": is_encryption_configured(),
        "enabled_channels": sum(1 for c in channels if c["enabled"] and c["configured"]),
        "configured_channels": sum(1 for c in channels if c["configured"]),
        "enabled_api_credentials": sum(1 for a in apis if a["enabled"] and a["configured"]),
        "preferences_completed": sum(1 for key, val in get_stored_preference_keys(db, user_id)),
        "preferences_total": len(PREF_KEYS),
        "default_home": prefs["ui_preferences"]["default_home"],
    }


def get_stored_preference_keys(db: Session, user_id: int) -> list[tuple[str, dict]]:
    return [
        (r.pref_key, r.value_json)
        for r in db.scalars(select(UserPreference).where(UserPreference.user_id == user_id)).all()
    ]


def export_preferences(db: Session, user_id: int) -> dict[str, Any]:
    """Export non-sensitive preferences only (never includes secrets)."""
    return {
        "version": 1,
        "user_id": user_id,
        "preferences": get_preferences(db, user_id),
        "notice": "仅包含非敏感偏好，不含任何 Token/Webhook/API Key。",
    }


def get_user_channel_configs(db: Session, user_id: int) -> dict[str, dict[str, Any]]:
    """Decrypt per-user channel configs for isolated dispatch (internal use only)."""
    out: dict[str, dict[str, Any]] = {}
    for row in db.scalars(
        select(UserNotificationChannel).where(
            UserNotificationChannel.user_id == user_id,
            UserNotificationChannel.enabled.is_(True),
        )
    ).all():
        if row.config_encrypted:
            out[row.channel_type] = decrypt_secret_payload(row.config_encrypted)
    return out


def mark_channel_test(db: Session, user_id: int, channel_type: str, ok: bool) -> None:
    row = _get_channel_row(db, user_id, channel_type)
    if row is None:
        return
    row.last_tested_at = datetime.now(UTC)
    row.last_test_ok = bool(ok)
    db.commit()
