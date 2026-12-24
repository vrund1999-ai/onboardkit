"""Record the values filled in from a row above (E11-S2).

Revision ID: 0005_filled_values
Revises: 0004_row_roles
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_filled_values"
down_revision = "0004_row_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "source_record",
        sa.Column(
            "filled", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
    )


def downgrade() -> None:
    op.drop_column("source_record", "filled")
