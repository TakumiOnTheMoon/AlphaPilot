"""Phase X: alert_cooldowns table (PostgreSQL-backed AlertCooldownStore).

Revision ID: 0021_alert_cooldowns
Revises: 0020_analytics_benchmark_fields
Create Date: 2026-12-25
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0021_alert_cooldowns"
down_revision: Union[str, None] = "0020_analytics_benchmark_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "alert_cooldowns",
        sa.Column("alert_key", sa.String(length=191), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("alert_key", name="pk_alert_cooldowns"),
    )
    op.create_index("ix_alert_cooldowns_expires_at", "alert_cooldowns", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_alert_cooldowns_expires_at", table_name="alert_cooldowns")
    op.drop_table("alert_cooldowns")
