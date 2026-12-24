"""Phase N: idempotent admin bootstrap CLI (never echoes or stores plaintext).

Usage:
    python -m app.worker.create_admin
    ADMIN_USERNAME=admin ADMIN_PASSWORD=... python -m app.worker.create_admin

Password comes from env `ADMIN_PASSWORD` or an interactive getpass prompt; the
plaintext is never printed or persisted — only a salted PBKDF2 hash goes to `users`.
"""

from __future__ import annotations

import getpass
import os
import sys

from sqlalchemy import select

from app.db.models import User
from app.db.session import session_scope
from app.domain.auth import PBKDF2_ALGORITHM, hash_password

MIN_PASSWORD_LENGTH = 8


def _read_password() -> str:
    env_pw = os.environ.get("ADMIN_PASSWORD", "")
    if env_pw:
        return env_pw
    return getpass.getpass("管理员密码（输入不回显）: ")


def create_admin(
    username: str | None = None,
    password: str | None = None,
    role: str = "admin",
) -> tuple[int, bool]:
    """Idempotently create or update an admin user; returns (user_id, created)."""
    name = (username or os.environ.get("ADMIN_USERNAME") or "admin").strip()
    if not name:
        raise ValueError("用户名不能为空")
    pwd = password if password is not None else _read_password()
    if not pwd or len(pwd) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"管理员密码长度至少 {MIN_PASSWORD_LENGTH} 位")
    with session_scope() as session:
        user = session.execute(select(User).where(User.username == name)).scalars().first()
        created = user is None
        if user is None:
            user = User(
                username=name,
                password_hash=hash_password(pwd),
                role=role,
                is_active=True,
            )
            session.add(user)
        else:
            user.password_hash = hash_password(pwd)
            user.role = role
            user.is_active = True
        session.flush()
        return user.id, created


def main() -> None:
    try:
        user_id, created = create_admin()
    except ValueError as exc:
        print(f"创建管理员失败: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    action = "已创建" if created else "已更新"
    print(f"{action}管理员账号 id={user_id}（密码仅以 {PBKDF2_ALGORITHM} 哈希保存，不回显）")


if __name__ == "__main__":
    main()
