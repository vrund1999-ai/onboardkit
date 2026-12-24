"""Record how each submitted text file was decoded (E11-S3).

Revision ID: 0006_file_encoding
Revises: 0005_filled_values
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_file_encoding"
down_revision = "0005_filled_values"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("submission_file", sa.Column("encoding", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("submission_file", "encoding")
