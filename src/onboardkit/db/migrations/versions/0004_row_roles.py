"""Mark what each stored row is (E11-S1).

Revision ID: 0004_row_roles
Revises: 0003_record_file
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_row_roles"
down_revision = "0003_record_file"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("source_record", sa.Column("role", sa.Text(), nullable=True))
    op.add_column("source_record", sa.Column("role_reason", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_source_record_role"),
        "source_record",
        "role IN ('preamble', 'header', 'data', 'blank', 'trailer', 'ignored')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_source_record_role"), "source_record", type_="check")
    op.drop_column("source_record", "role_reason")
    op.drop_column("source_record", "role")
