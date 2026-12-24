"""Phase S: watchlist_items.tags_json (JSONB array) + GIN index.

Revision ID: 0016_watchlist_tags
Revises: 0015_screener_presets
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_watchlist_tags"
down_revision: Union[str, None] = "0015_screener_presets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "watchlist_items",
        sa.Column(
            "tags_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.create_index(
        "ix_watchlist_items_tags_json",
        "watchlist_items",
        ["tags_json"],
        unique=False,
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_watchlist_items_tags_json", table_name="watchlist_items")
    op.drop_column("watchlist_items", "tags_json")
