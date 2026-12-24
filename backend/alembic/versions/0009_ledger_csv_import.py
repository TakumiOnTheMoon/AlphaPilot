"""Phase M: ledger CSV import provenance (source + external_ref) on ledger_transactions.

Adds two nullable/defaulted columns so imported rows can be traced back to a CSV
fingerprint without breaking the append-only fact model (no data mutation, no delete).

Revision ID: 0009_ledger_csv_import
Revises: 0008_market_sync_runs
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_ledger_csv_import"
down_revision: Union[str, None] = "0008_market_sync_runs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "ledger_transactions",
        sa.Column("source", sa.String(length=32), nullable=False, server_default="manual"),
    )
    op.add_column(
        "ledger_transactions",
        sa.Column("external_ref", sa.String(length=128), nullable=True),
    )
    op.create_index(
        "ix_ledger_transactions_external_ref",
        "ledger_transactions",
        ["external_ref"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_ledger_transactions_external_ref", table_name="ledger_transactions")
    op.drop_column("ledger_transactions", "external_ref")
    op.drop_column("ledger_transactions", "source")
