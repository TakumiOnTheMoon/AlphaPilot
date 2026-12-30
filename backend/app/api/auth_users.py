"""Admin-only multi-user management (create, rename, role, activation, password reset).

Never returns password hashes, TOTP secrets or recovery codes; generated passwords are
returned exactly once on creation and only stored as salted PBKDF2 hashes.
"""

from __future__ import annotations

import re
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_db, require_authenticated_user
from app.db.models import User, UserPasskey
from app.domain.auth import MIN_SECRET_LENGTH, hash_password
from app.services.auth_sessions import record_auth_audit_safely

router = APIRouter(tags=["auth"])

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,64}$")
ALLOWED_ROLES = frozenset({"admin", "viewer"})


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": {"code": code, "message": message}})


def require_admin(user: CurrentUser = Depends(require_authenticated_user)) -> CurrentUser:
    """Only authenticated admins may manage users."""
    if user.role != "admin":
        raise _error(403, "forbidden", "仅管理员可管理用户")
    return user


class UserCreateIn(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str | None = Field(default=None, max_length=256)
    role: str = Field(default="viewer", max_length=32)
    is_active: bool = True


class UserUpdateIn(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=64)
    password: str | None = Field(default=None, max_length=256)
    role: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None


class ManagedUserOut(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool
    totp_enabled: bool
    recovery_codes_remaining: int
    passkey_count: int
    created_at: datetime | None = None
    updated_at: datetime | None = None


class UserCreatedOut(BaseModel):
    user: ManagedUserOut
    generated_password: str | None = None
    notice: str = "密码仅以 PBKDF2 哈希保存；自动生成密码仅返回一次，请妥善转交。"


class UserListOut(BaseModel):
    items: list[ManagedUserOut]
    total: int


def _validate_username(raw: str) -> str:
    username = raw.strip()
    if not USERNAME_PATTERN.match(username):
        raise _error(422, "invalid_username", "用户名需为 3~64 位字母、数字、下划线、点或连字符")
    return username


def _to_out(db: Session, user: User) -> ManagedUserOut:
    passkeys = (
        db.scalar(select(func.count(UserPasskey.id)).where(UserPasskey.user_id == user.id)) or 0
    )
    return ManagedUserOut(
        id=user.id,
        username=user.username,
        role=user.role,
        is_active=user.is_active,
        totp_enabled=user.totp_enabled,
        recovery_codes_remaining=len(user.recovery_codes_hashes or []),
        passkey_count=passkeys,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _ensure_active_admin_remains(
    db: Session, target: User, *, next_role: str, next_active: bool
) -> None:
    if target.role == "admin" and target.is_active and (next_role != "admin" or not next_active):
        active_admins = (
            db.scalar(
                select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))
            )
            or 0
        )
        if active_admins <= 1:
            raise _error(409, "last_admin", "不能停用或降级最后一个活跃管理员")


@router.get("/auth/users", response_model=UserListOut)
def list_users(
    _admin: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserListOut:
    users = db.execute(select(User).order_by(User.id)).scalars().all()
    items = [_to_out(db, u) for u in users]
    return UserListOut(items=items, total=len(items))


@router.post("/auth/users", response_model=UserCreatedOut)
def create_user(
    payload: UserCreateIn,
    request: Request,
    admin: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserCreatedOut:
    username = _validate_username(payload.username)
    if payload.role not in ALLOWED_ROLES:
        raise _error(422, "invalid_role", "角色仅支持 admin 或 viewer")
    if payload.password is not None and len(payload.password) < MIN_SECRET_LENGTH:
        raise _error(422, "weak_password", f"密码长度至少 {MIN_SECRET_LENGTH} 位")
    existing = db.execute(select(User).where(User.username == username)).scalars().first()
    if existing is not None:
        raise _error(409, "username_exists", "用户名已存在")
    generated = payload.password
    if generated is None:
        generated = secrets.token_urlsafe(18)
    user = User(
        username=username,
        password_hash=hash_password(generated),
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    record_auth_audit_safely(db, "user_created", user_id=admin.user_id, request=request)
    db.commit()
    db.refresh(user)
    return UserCreatedOut(
        user=_to_out(db, user),
        generated_password=generated if payload.password is None else None,
    )


@router.patch("/auth/users/{user_id}", response_model=ManagedUserOut)
def update_user(
    user_id: int,
    payload: UserUpdateIn,
    request: Request,
    admin: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ManagedUserOut:
    user = db.get(User, user_id)
    if user is None:
        raise _error(404, "user_not_found", "用户不存在")
    next_role = payload.role if payload.role is not None else user.role
    next_active = payload.is_active if payload.is_active is not None else user.is_active
    if next_role not in ALLOWED_ROLES:
        raise _error(422, "invalid_role", "角色仅支持 admin 或 viewer")
    _ensure_active_admin_remains(db, user, next_role=next_role, next_active=next_active)
    if payload.username is not None:
        username = _validate_username(payload.username)
        duplicate = (
            db.execute(select(User).where(User.username == username, User.id != user_id))
            .scalars()
            .first()
        )
        if duplicate is not None:
            raise _error(409, "username_exists", "用户名已存在")
        user.username = username
    if payload.password is not None:
        if len(payload.password) < MIN_SECRET_LENGTH:
            raise _error(422, "weak_password", f"密码长度至少 {MIN_SECRET_LENGTH} 位")
        user.password_hash = hash_password(payload.password)
    user.role = next_role
    user.is_active = next_active
    record_auth_audit_safely(db, "user_updated", user_id=admin.user_id, request=request)
    db.commit()
    db.refresh(user)
    return _to_out(db, user)
