"""Phase Q: portfolio_accounts (broker label, default flag, note) + account meta column.

Existing accounts rows are kept as-is; the default account keeps ``is_default=true``.
The ``ledger_transactions.account_id`` foreign key is unchanged, so no ledger facts are
rewritten (ledger stays the single append-only source of truth).

Revision ID: 0013_portfolio_accounts
Revises: 0012_strategy_presets
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013_portfolio_accounts"
down_revision: Union[str, None] = "0012_strategy_presets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "portfolio_accounts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("broker_label", sa.String(length=128), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="CNY"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("note", sa.Text(), nullable=True),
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
        sa.UniqueConstraint("name", name="uq_portfolio_accounts_name"),
    )
    op.create_index(
        "ix_portfolio_accounts_is_default", "portfolio_accounts", ["is_default"]
    )
    # Carry over existing ledger accounts (Phase C `accounts`) into the account registry
    # without touching any ledger fact; the historical default account is flagged default.
    op.execute(
        """
        INSERT INTO portfolio_accounts (name, currency, is_default, note, created_at, updated_at)
        SELECT a.name, a.currency, a.is_default, a.benchmark_note, a.created_at, a.updated_at
        FROM accounts a
        WHERE NOT EXISTS (
            SELECT 1 FROM portfolio_accounts p WHERE p.name = a.name
        )
        """
    )


def downgrade() -> None:
    op.drop_index("ix_portfolio_accounts_is_default", table_name="portfolio_accounts")
    op.drop_table("portfolio_accounts")
