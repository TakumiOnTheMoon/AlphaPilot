"""Phase W: symbol_analytics_snapshots table (per-symbol analytics snapshots).

Revision ID: 0019_symbol_analytics_snapshots
Revises: 0018_auth_sessions_audit
Create Date: 2026-12-25
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019_symbol_analytics_snapshots"
down_revision: Union[str, None] = "0018_auth_sessions_audit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "symbol_analytics_snapshots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column(
            "metrics_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("data_source", sa.String(length=32), nullable=False, server_default="mock"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_symbol_analytics_snapshots"),
        sa.UniqueConstraint(
            "symbol", "as_of_date", name="uq_symbol_analytics_snapshots_symbol_date"
        ),
    )
    op.create_index(
        "ix_symbol_analytics_snapshots_symbol_date",
        "symbol_analytics_snapshots",
        ["symbol", "as_of_date"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_symbol_analytics_snapshots_symbol_date", table_name="symbol_analytics_snapshots"
    )
    op.drop_table("symbol_analytics_snapshots")
