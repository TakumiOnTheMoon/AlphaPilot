"""Phase D: AI research notes with evidence refs (ADR-0008).

Revision ID: 0004_ai_evidence
Revises: 0003_portfolio_ledger
Create Date: 2026-12-23
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_ai_evidence"
down_revision: Union[str, None] = "0003_portfolio_ledger"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_research_notes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("security_id", sa.Integer(), nullable=False),
        sa.Column("query_params", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=True),
        sa.Column("provider", sa.String(length=64), nullable=False, server_default="deterministic_mock"),
        sa.Column("model", sa.String(length=64), nullable=False, server_default="deterministic-rules-v1"),
        sa.Column("prompt_version", sa.String(length=32), nullable=False, server_default="evidence-brief-v1"),
        sa.Column("input_snapshot", sa.String(length=128), nullable=False),
        sa.Column("data_snapshot", sa.String(length=128), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("evidence_refs", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("output", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="success"),
        sa.Column("captured_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ai_research_notes"),
        sa.ForeignKeyConstraint(
            ["security_id"], ["security_master.security_id"],
            name="fk_ai_research_notes_security_id_security_master",
        ),
    )


def downgrade() -> None:
    op.drop_table("ai_research_notes")
