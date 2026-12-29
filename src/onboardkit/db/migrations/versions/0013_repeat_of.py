"""Which row a repeated row repeats (E15-S2).

Revision ID: 0013_repeat_of
Revises: 0012_submission_in_model
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013_repeat_of"
down_revision = "0012_submission_in_model"
branch_labels = None
depends_on = None

NAME = "fk_source_record_firm_id_repeat_of_id_source_record"


def upgrade() -> None:
    op.add_column("source_record", sa.Column("repeat_of_id", sa.BigInteger))
    op.create_foreign_key(
        NAME,
        "source_record",
        "source_record",
        ["firm_id", "repeat_of_id"],
        ["firm_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(NAME, "source_record", type_="foreignkey")
    op.drop_column("source_record", "repeat_of_id")
