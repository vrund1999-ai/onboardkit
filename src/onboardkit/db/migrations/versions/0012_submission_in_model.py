"""Which submission the firm's model was built from (E15-S1).

Revision ID: 0012_submission_in_model
Revises: 0011_firm_names
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012_submission_in_model"
down_revision = "0011_firm_names"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "submission",
        sa.Column("in_model", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    # A model built before this migration is known by where its values came from.
    op.execute(
        "UPDATE submission s SET in_model = true WHERE EXISTS ("
        "SELECT 1 FROM value_origin o "
        "JOIN source_record r ON r.id = o.source_record_id "
        "JOIN submission_file f ON f.id = r.submission_file_id "
        "WHERE f.submission_id = s.id)"
    )


def downgrade() -> None:
    op.drop_column("submission", "in_model")
