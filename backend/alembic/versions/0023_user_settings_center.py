"""v0.23.0: multi-user encrypted settings center (3 tables).

Revision ID: 0023_user_settings_center
Revises: 0022_request_metrics_and_alerts
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023_user_settings_center"
down_revision: Union[str, None] = "0022_request_metrics_and_alerts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_notification_channels",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("channel_type", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("config_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("masked_hint", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_test_ok", sa.Boolean(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_notification_channels_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_user_notification_channels"),
        sa.UniqueConstraint("user_id", "channel_type", name="uq_user_notification_channels_user_channel"),
    )
    op.create_index("ix_user_notification_channels_user_id", "user_notification_channels", ["user_id"])

    op.create_table(
        "user_api_credentials",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("service_key", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("base_url", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("model_name", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("secret_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("masked_hint", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_test_ok", sa.Boolean(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_api_credentials_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_user_api_credentials"),
        sa.UniqueConstraint("user_id", "service_key", name="uq_user_api_credentials_user_service"),
    )
    op.create_index("ix_user_api_credentials_user_id", "user_api_credentials", ["user_id"])

    op.create_table(
        "user_preferences",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("pref_key", sa.String(length=64), nullable=False),
        sa.Column("value_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_preferences_user_id"),
        sa.PrimaryKeyConstraint("id", name="pk_user_preferences"),
        sa.UniqueConstraint("user_id", "pref_key", name="uq_user_preferences_user_pref"),
    )
    op.create_index("ix_user_preferences_user_id", "user_preferences", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_user_preferences_user_id", table_name="user_preferences")
    op.drop_table("user_preferences")
    op.drop_index("ix_user_api_credentials_user_id", table_name="user_api_credentials")
    op.drop_table("user_api_credentials")
    op.drop_index("ix_user_notification_channels_user_id", table_name="user_notification_channels")
    op.drop_table("user_notification_channels")
