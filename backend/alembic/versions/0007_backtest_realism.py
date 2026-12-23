"""Phase H: backtest realism extension (A-share rules, fee model, benchmark, IS/OOS).

Revision ID: 0007_backtest_realism
Revises: 0006_backtest_runs
Create Date: 2026-12-23
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_backtest_realism"
down_revision: Union[str, None] = "0006_backtest_runs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "backtest_runs",
        sa.Column("market_rules", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
    )
    op.add_column(
        "backtest_runs",
        sa.Column("fee_model", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
    )
    op.add_column("backtest_runs", sa.Column("benchmark_security_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_backtest_runs_benchmark_security_id_security_master",
        "backtest_runs",
        "security_master",
        ["benchmark_security_id"],
        ["security_id"],
    )
    op.add_column(
        "backtest_runs",
        sa.Column("benchmark_metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
    )
    op.add_column(
        "backtest_runs",
        sa.Column("benchmark_curve", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
    )
    op.add_column(
        "backtest_runs",
        sa.Column("split_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
    )
    op.add_column(
        "backtest_runs",
        sa.Column("in_sample_metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
    )
    op.add_column(
        "backtest_runs",
        sa.Column("oos_metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
    )
    op.add_column(
        "backtest_runs",
        sa.Column("blocked_signals", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_constraint("fk_backtest_runs_benchmark_security_id_security_master", "backtest_runs", type_="foreignkey")
    op.drop_column("backtest_runs", "blocked_signals")
    op.drop_column("backtest_runs", "oos_metrics")
    op.drop_column("backtest_runs", "in_sample_metrics")
    op.drop_column("backtest_runs", "split_config")
    op.drop_column("backtest_runs", "benchmark_curve")
    op.drop_column("backtest_runs", "benchmark_metrics")
    op.drop_column("backtest_runs", "benchmark_security_id")
    op.drop_column("backtest_runs", "fee_model")
    op.drop_column("backtest_runs", "market_rules")
