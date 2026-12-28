"""Record the clean values of each data row (E12-S4).

Revision ID: 0007_standardized
Revises: 0006_file_encoding
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007_standardized"
down_revision = "0006_file_encoding"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "source_record",
        sa.Column(
            "standardized",
            postgresql.JSONB(none_as_null=True, astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("source_record", "standardized")
