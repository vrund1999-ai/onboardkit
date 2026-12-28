"""Record why a data row was not fully used (E13-S3).

Revision ID: 0010_unused_reason
Revises: 0009_origin_chosen
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010_unused_reason"
down_revision = "0009_origin_chosen"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("source_record", sa.Column("unused_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("source_record", "unused_reason")
