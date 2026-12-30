"""create page_layouts (the blocks on a page, in order; no row means the default)

Additive: no stored row changes, and code from before this revision never reads it.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "page_layouts",
        sa.Column("page", sa.String(length=32), primary_key=True),
        sa.Column("blocks", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("page_layouts")
