"""Say which submitted file each source record came from (E10-S2).

Revision ID: 0003_record_file
Revises: 0002_submissions
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_record_file"
down_revision = "0002_submissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("source_record", sa.Column("submission_file_id", sa.BigInteger(), nullable=False))
    op.create_index(
        op.f("ix_source_record_firm_id_submission_file_id"),
        "source_record",
        ["firm_id", "submission_file_id"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_source_record_firm_id_submission_file_id_submission_file"),
        "source_record",
        "submission_file",
        ["firm_id", "submission_file_id"],
        ["firm_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_source_record_firm_id_submission_file_id_submission_file"),
        "source_record",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_source_record_firm_id_submission_file_id"), table_name="source_record")
    op.drop_column("source_record", "submission_file_id")
