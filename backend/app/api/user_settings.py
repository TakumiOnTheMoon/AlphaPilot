"""F30: per-user encrypted settings center APIs (strict user_id isolation, secret-free reads)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_auth
from app.core.secret_crypto import EncryptionNotConfigured, is_encryption_configured
from app.domain.notifier import dispatch_user_notifications
from app.services import user_settings_service as svc
from app.services.notifications.channels import NotificationMessage

router = APIRouter(tags=["settings"])


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def _user_id(user: CurrentUser) -> int:
    """Personal encrypted settings require a real logged-in user (no global .env fallback)."""
    if user.user_id is None or not user.authenticated:
        raise _error(401, "unauthorized", "请先登录后再访问个人配置中心")
    return int(user.user_id)


class ChannelUpsertIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    config: dict[str, str] | None = Field(default=None, max_length=12)


class ApiCredentialUpsertIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    provider: str | None = Field(default=None, max_length=64)
    base_url: str | None = Field(default=None, max_length=512)
    model_name: str | None = Field(default=None, max_length=128)
    secret: str | None = Field(default=None, max_length=4096)


class PreferenceUpsertIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: dict[str, Any]


@router.get("/settings/channels")
def list_channels(
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    return {
        "channels": svc.get_channels(db, uid),
        "encryption_ready": is_encryption_configured(),
        "notice": "仅返回脱敏状态；留空密钥表示保持原值，永不回传明文。",
    }


@router.put("/settings/channels/{channel_type}")
def save_channel(
    channel_type: str,
    payload: ChannelUpsertIn,
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    if channel_type not in svc.CHANNEL_TYPES:
        raise _error(422, "unknown_channel", f"未知推送渠道: {channel_type}")
    try:
        return svc.upsert_channel(
            db, uid, channel_type, enabled=payload.enabled, config=payload.config
        )
    except EncryptionNotConfigured as exc:
        raise _error(503, "encryption_not_configured", str(exc)) from exc
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc


@router.delete("/settings/channels/{channel_type}")
def remove_channel(
    channel_type: str,
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    if channel_type not in svc.CHANNEL_TYPES:
        raise _error(422, "unknown_channel", f"未知推送渠道: {channel_type}")
    return {"deleted": svc.delete_channel(db, uid, channel_type), "channel": channel_type}


@router.post("/settings/channels/{channel_type}/test")
def test_channel(
    channel_type: str,
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    if channel_type not in svc.CHANNEL_TYPES:
        raise _error(422, "unknown_channel", f"未知推送渠道: {channel_type}")
    configs = svc.get_user_channel_configs(db, uid)
    if channel_type not in configs:
        raise _error(400, "not_configured", "该渠道尚未配置或已停用，请先保存凭证")
    results = dispatch_user_notifications(
        NotificationMessage(
            title="AlphaPilot 个人推送通道测试",
            markdown_body="研究辅助测试消息：个人通道配置有效，不构成投资建议。",
            severity="info",
            tags=["测试"],
        ),
        {channel_type: configs[channel_type]},
        channels=[channel_type],
    )
    ok = bool(results and results[0].ok)
    svc.mark_channel_test(db, uid, channel_type, ok)
    return {
        "channel": channel_type,
        "results": [r.__dict__ for r in results],
        "channel_state": next(c for c in svc.get_channels(db, uid) if c["channel"] == channel_type),
    }


def probe_api_credential(
    *,
    provider: str,
    base_url: str,
    model_name: str,
    has_secret: bool,
    transport: Any = None,
) -> dict[str, Any]:
    """Lightweight connectivity check; no external network unless a transport is injected."""
    if not has_secret:
        return {"ok": False, "code": "not_configured", "detail": "尚未保存 API Key"}
    if base_url and not (base_url.startswith("https://") or base_url.startswith("http://")):
        return {
            "ok": False,
            "code": "invalid_base_url",
            "detail": "Base URL 必须以 http(s):// 开头",
        }
    if transport is not None:
        status = transport(provider, base_url, model_name)
        return {"ok": 200 <= status < 300, "status_code": status, "detail": "连通性校验完成"}
    return {"ok": True, "code": "configured_only", "detail": "凭证已保存（默认不执行外网探测）"}


@router.get("/settings/api-keys")
def list_api_keys(
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    return {
        "credentials": svc.get_api_credentials(db, uid),
        "encryption_ready": is_encryption_configured(),
        "notice": "密钥仅加密存储，读取接口永不回传明文。",
    }


@router.put("/settings/api-keys/{service_key}")
def save_api_key(
    service_key: str,
    payload: ApiCredentialUpsertIn,
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    try:
        return svc.upsert_api_credential(
            db,
            uid,
            service_key,
            enabled=payload.enabled,
            provider=payload.provider,
            base_url=payload.base_url,
            model_name=payload.model_name,
            secret=payload.secret,
        )
    except EncryptionNotConfigured as exc:
        raise _error(503, "encryption_not_configured", str(exc)) from exc
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc


@router.delete("/settings/api-keys/{service_key}")
def remove_api_key(
    service_key: str,
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    return {"deleted": svc.delete_api_credential(db, uid, service_key), "service_key": service_key}


@router.post("/settings/api-keys/{service_key}/test")
def test_api_key(
    service_key: str,
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    cred = next(
        (c for c in svc.get_api_credentials(db, uid) if c["service_key"] == service_key), None
    )
    if cred is None:
        raise _error(404, "not_found", f"未找到服务凭证: {service_key}")
    probe = probe_api_credential(
        provider=cred["provider"],
        base_url=cred["base_url"],
        model_name=cred["model_name"],
        has_secret=cred["configured"],
    )
    svc.mark_api_credential_test(db, uid, service_key, probe["ok"])
    return {**probe, "credential": cred}


@router.get("/settings/preferences")
def list_preferences(
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    return {"preferences": svc.get_preferences(db, uid), "available_keys": list(svc.PREF_KEYS)}


@router.put("/settings/preferences/{pref_key}")
def save_preference(
    pref_key: str,
    payload: PreferenceUpsertIn,
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    try:
        return {
            "pref_key": pref_key,
            "value": svc.upsert_preference(db, uid, pref_key, payload.value),
        }
    except ValueError as exc:
        raise _error(422, "validation_error", str(exc)) from exc


@router.get("/settings/preferences/export")
def export_preferences(
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    return svc.export_preferences(db, uid)


@router.get("/settings/overview")
def settings_overview(
    user: CurrentUser = Depends(require_auth),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    uid = _user_id(user)
    return svc.get_overview(db, uid)
