"""A22: per-user encrypted settings service (CRUD, secret preservation, isolation)."""

from __future__ import annotations

import os

import pytest

DATABASE_URL = os.environ.get("DATABASE_URL", "")
IS_PG = DATABASE_URL.startswith("postgresql")


def _pg_available() -> bool:
    if not IS_PG:
        return False
    try:
        from sqlalchemy import create_engine

        with create_engine(DATABASE_URL).connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not _pg_available(), reason="PostgreSQL not available"),
]


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    from app.core.config import get_settings
    from app.db.models import User
    from app.db.session import session_scope

    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", "unit-test-master-key")
    get_settings.cache_clear()
    with session_scope() as db:
        users = []
        for name in ("settings_a", "settings_b"):
            u = db.scalars(
                __import__("sqlalchemy").select(User).where(User.username == name)
            ).first()
            if not u:
                u = User(username=name, role="user", password_hash="x")
                db.add(u)
                db.flush()
            users.append(u.id)
    yield users
    get_settings.cache_clear()


def test_user_settings_service_crud_and_isolation(_setup):
    from app.core.config import get_settings
    from app.core.secret_crypto import EncryptionNotConfigured
    from app.db.session import session_scope
    from app.domain.alert_rules_engine import build_alert_rule_config, evaluate_alert_rules
    from app.services import user_settings_service as svc

    uid_a, uid_b = _setup
    with session_scope() as db:
        assert len(svc.get_channels(db, uid_a)) == 7
        assert all(not c["configured"] for c in svc.get_channels(db, uid_a))
        assert set(svc.get_preferences(db, uid_a)) == set(svc.PREF_KEYS)

        # Missing master key -> explicit refusal (no partial plaintext write).
        get_settings.cache_clear()
        import os as _os

        old = _os.environ.pop("SETTINGS_ENCRYPTION_KEY", None)
        get_settings.cache_clear()
        with pytest.raises(EncryptionNotConfigured):
            svc.upsert_channel(
                db,
                uid_a,
                "feishu",
                enabled=True,
                config={"webhook_url": "https://example.invalid/hook"},
            )
        if old is not None:
            _os.environ["SETTINGS_ENCRYPTION_KEY"] = old
        get_settings.cache_clear()

        saved = svc.upsert_channel(
            db,
            uid_a,
            "feishu",
            enabled=True,
            config={"webhook_url": "https://example.invalid/hook?k=SECRET99"},
        )
        assert saved["configured"] is True and saved["masked_hint"] == "****ET99"
        assert "SECRET99" not in str(saved)
        configs_a = svc.get_user_channel_configs(db, uid_a)
        assert configs_a["feishu"]["webhook_url"].endswith("SECRET99")
        assert svc.get_user_channel_configs(db, uid_b) == {}

        # Enabled-only update preserves old secret.
        toggled = svc.upsert_channel(db, uid_a, "feishu", enabled=False)
        assert toggled["enabled"] is False and toggled["masked_hint"] == "****ET99"
        assert svc.get_user_channel_configs(db, uid_a) == {}

        cred = svc.upsert_api_credential(
            db,
            uid_a,
            "llm_assistant",
            enabled=True,
            provider="openai",
            base_url="https://api.example.invalid/v1",
            model_name="gpt-test",
            secret="sk-abcdef1234",
        )
        assert cred["masked_hint"] == "****1234" and "sk-abcdef1234" not in str(cred)
        assert svc.get_api_credentials(db, uid_b)[0]["configured"] is False

        # Preferences validation + user isolation.
        saved_pref = svc.upsert_preference(
            db, uid_a, "trading_defaults", {"fee_bps": 12, "drift_threshold": 0.08}
        )
        assert saved_pref["fee_bps"] == 12 and saved_pref["initial_capital"] == 100000
        assert svc.get_preferences(db, uid_b)["trading_defaults"]["fee_bps"] == 10
        with pytest.raises(ValueError):
            svc.upsert_preference(db, uid_a, "trading_defaults", {"fee_bps": 9999})

        cfg, enabled = build_alert_rule_config(
            {"portfolio_drift_enabled": False, "drift_threshold": 0.08}
        )
        assert "portfolio_drift" not in enabled
        triggers = evaluate_alert_rules(
            cfg,
            current_positions={"A": 60, "B": 40},
            cash_balance=0,
            target_weights={"A": 0.5, "B": 0.5},
            prices={"A": 10, "B": 10},
            enabled_rules=enabled,
        )
        assert all(t.rule_id != "portfolio_drift" for t in triggers)

        assert svc.delete_channel(db, uid_a, "feishu") is True
        assert svc.delete_api_credential(db, uid_a, "llm_assistant") is True
        assert svc.get_overview(db, uid_a)["encryption_ready"] is True
        assert "secret" not in str(svc.export_preferences(db, uid_a)).lower() or "不含任何" in str(
            svc.export_preferences(db, uid_a)
        )
