"""What the columns of an unfamiliar file stand for (E19-S1).

Revision ID: 0016_column_mapping
Revises: 0015_ai_exchange
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0016_column_mapping"
down_revision = "0015_ai_exchange"
branch_labels = None
depends_on = None


def upgrade() -> None:
    table = "column_mapping"
    op.create_table(
        table,
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger, nullable=False),
        sa.Column("submission_file_id", sa.BigInteger, nullable=False),
        sa.Column("layout", sa.Text, nullable=False),
        sa.Column("columns", JSONB, nullable=False),
        sa.Column("origin", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name=f"pk_{table}"),
        sa.UniqueConstraint("firm_id", "id", name=f"uq_{table}_firm_id_id"),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=f"fk_{table}_firm_id_firm", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "submission_file_id"],
            ["submission_file.firm_id", "submission_file.id"],
            name=f"fk_{table}_firm_id_submission_file_id_submission_file",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("origin IN ('hand', 'service')", name="origin"),
        sa.CheckConstraint(
            "status IN ('proposed', 'approved', 'rejected', 'superseded')", name="status"
        ),
    )
    op.create_index(
        f"ix_{table}_firm_id_submission_file_id", table, ["firm_id", "submission_file_id"]
    )


def downgrade() -> None:
    op.drop_table("column_mapping")
