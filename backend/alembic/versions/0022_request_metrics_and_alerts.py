"""Phase Y: system_runtime_events table (lightweight runtime/diagnostics event log).

Revision ID: 0022_request_metrics_and_alerts
Revises: 0021_alert_cooldowns
Create Date: 2026-12-25
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0022_request_metrics_and_alerts"
down_revision: Union[str, None] = "0021_alert_cooldowns"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "system_runtime_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="info"),
        sa.Column("source", sa.String(length=64), nullable=False, server_default="app"),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_system_runtime_events"),
    )
    op.create_index(
        "ix_system_runtime_events_event_type_created_at",
        "system_runtime_events",
        ["event_type", "created_at"],
    )
    op.create_index(
        "ix_system_runtime_events_severity_created_at",
        "system_runtime_events",
        ["severity", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_system_runtime_events_severity_created_at", table_name="system_runtime_events"
    )
    op.drop_index(
        "ix_system_runtime_events_event_type_created_at", table_name="system_runtime_events"
    )
    op.drop_table("system_runtime_events")
