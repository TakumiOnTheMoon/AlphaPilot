"""Phase P: strategy_presets table for saved backtest parameter presets.

Revision ID: 0012_strategy_presets
Revises: 0011_auth_mfa_passkeys
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012_strategy_presets"
down_revision: Union[str, None] = "0011_auth_mfa_passkeys"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "strategy_presets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False, server_default="single"),
        sa.Column("strategy_type", sa.String(length=32), nullable=False),
        sa.Column(
            "params_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "symbols_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", "mode", name="uq_strategy_presets_name_mode"),
    )
    op.create_index("ix_strategy_presets_mode", "strategy_presets", ["mode"])


def downgrade() -> None:
    op.drop_index("ix_strategy_presets_mode", table_name="strategy_presets")
    op.drop_table("strategy_presets")
