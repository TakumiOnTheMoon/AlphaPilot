"""Phase X: benchmark fields on symbol_analytics_snapshots (beta/correlation/alpha/window).

Revision ID: 0020_analytics_benchmark_fields
Revises: 0019_symbol_analytics_snapshots
Create Date: 2026-12-25
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0020_analytics_benchmark_fields"
down_revision: Union[str, None] = "0019_symbol_analytics_snapshots"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "symbol_analytics_snapshots",
        sa.Column("benchmark_symbol", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "symbol_analytics_snapshots",
        sa.Column("alpha_annualized", sa.Float(), nullable=True),
    )
    op.add_column(
        "symbol_analytics_snapshots",
        sa.Column("correlation_to_benchmark", sa.Float(), nullable=True),
    )
    op.add_column(
        "symbol_analytics_snapshots",
        sa.Column("benchmark_window_days", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("symbol_analytics_snapshots", "benchmark_window_days")
    op.drop_column("symbol_analytics_snapshots", "correlation_to_benchmark")
    op.drop_column("symbol_analytics_snapshots", "alpha_annualized")
    op.drop_column("symbol_analytics_snapshots", "benchmark_symbol")
