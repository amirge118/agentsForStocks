"""create symbol_classifications (the user's sector and niche per stock; no row means none)

Additive: no stored row changes, and code from before this revision never reads it.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "symbol_classifications",
        sa.Column("symbol", sa.String(length=10), primary_key=True),
        sa.Column("sector", sa.String(length=32), nullable=True),
        sa.Column("niche", sa.String(length=40), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("symbol_classifications")
