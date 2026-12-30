"""What a person decided about two mentions (E22-S1).

Revision ID: 0018_match_decision
Revises: 0017_match_suggestion
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0018_match_decision"
down_revision = "0017_match_suggestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    table = "match_decision"
    op.create_table(
        table,
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger, nullable=False),
        sa.Column("submission_id", sa.BigInteger, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("left_record_id", sa.BigInteger, nullable=False),
        sa.Column("left_slot", sa.Text, nullable=False),
        sa.Column("right_record_id", sa.BigInteger, nullable=False),
        sa.Column("right_slot", sa.Text, nullable=False),
        sa.Column("decision", sa.Text, nullable=False),
        sa.Column(
            "decided_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id", name=f"pk_{table}"),
        sa.UniqueConstraint("firm_id", "id", name=f"uq_{table}_firm_id_id"),
        sa.UniqueConstraint(
            "firm_id",
            "left_record_id",
            "left_slot",
            "right_record_id",
            "right_slot",
            name="uq_match_decision_pair",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=f"fk_{table}_firm_id_firm", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "submission_id"],
            ["submission.firm_id", "submission.id"],
            name=f"fk_{table}_firm_id_submission_id_submission",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "left_record_id"],
            ["source_record.firm_id", "source_record.id"],
            name=f"fk_{table}_firm_id_left_record_id_source_record",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "right_record_id"],
            ["source_record.firm_id", "source_record.id"],
            name=f"fk_{table}_firm_id_right_record_id_source_record",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("kind IN ('person', 'household')", name="kind"),
        sa.CheckConstraint("decision IN ('approved', 'rejected')", name="decision"),
    )
    op.create_index(f"ix_{table}_firm_id_submission_id", table, ["firm_id", "submission_id"])


def downgrade() -> None:
    op.drop_table("match_decision")
