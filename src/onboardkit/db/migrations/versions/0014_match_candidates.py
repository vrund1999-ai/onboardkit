"""Matching candidates and their evidence (E20-S3).

Revision ID: 0014_match_candidates
Revises: 0013_repeat_of
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014_match_candidates"
down_revision = "0013_repeat_of"
branch_labels = None
depends_on = None


def _reference(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["firm_id", column],
        [f"{target}.firm_id", f"{target}.id"],
        name=f"fk_{table}_firm_id_{column}_{target}",
        ondelete="RESTRICT",
    )


def _key(table: str) -> tuple[sa.schema.SchemaItem, ...]:
    return (
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger, nullable=False),
        sa.PrimaryKeyConstraint("id", name=f"pk_{table}"),
        sa.UniqueConstraint("firm_id", "id", name=f"uq_{table}_firm_id_id"),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=f"fk_{table}_firm_id_firm", ondelete="RESTRICT"
        ),
    )


def upgrade() -> None:
    table = "match_candidate"
    op.create_table(
        table,
        *_key(table),
        sa.Column("submission_id", sa.BigInteger, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("left_record_id", sa.BigInteger, nullable=False),
        sa.Column("left_slot", sa.Text, nullable=False),
        sa.Column("right_record_id", sa.BigInteger, nullable=False),
        sa.Column("right_slot", sa.Text, nullable=False),
        sa.Column("rule", sa.Text, nullable=False),
        sa.Column("verdict", sa.Text, nullable=False),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=False),
        sa.Column("same_group", sa.Boolean, nullable=False),
        _reference(table, "submission_id", "submission"),
        _reference(table, "left_record_id", "source_record"),
        _reference(table, "right_record_id", "source_record"),
        sa.CheckConstraint("kind IN ('person', 'household')", name="kind"),
        sa.CheckConstraint("verdict IN ('match', 'uncertain', 'different')", name="verdict"),
    )
    op.create_index("ix_match_candidate_firm_id_submission_id", table, ["firm_id", "submission_id"])

    table = "match_evidence"
    op.create_table(
        table,
        *_key(table),
        sa.Column("candidate_id", sa.BigInteger, nullable=False),
        sa.Column("fact", sa.Text, nullable=False),
        sa.Column("finding", sa.Text, nullable=False),
        sa.Column("supports", sa.Boolean, nullable=False),
        sa.Column("strong", sa.Boolean, nullable=False),
        _reference(table, "candidate_id", "match_candidate"),
    )
    op.create_index("ix_match_evidence_firm_id_candidate_id", table, ["firm_id", "candidate_id"])


def downgrade() -> None:
    op.drop_table("match_evidence")
    op.drop_table("match_candidate")
