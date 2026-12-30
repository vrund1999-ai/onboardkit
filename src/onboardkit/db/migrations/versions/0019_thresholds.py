"""Per-firm thresholds, and what was done because of one (E22-S3).

Revision ID: 0019_thresholds
Revises: 0018_match_decision
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0019_thresholds"
down_revision = "0018_match_decision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "firm_setting",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger, nullable=False),
        sa.Column("mapping_threshold", sa.Numeric(3, 2)),
        sa.Column("merge_threshold", sa.Numeric(3, 2)),
        sa.PrimaryKeyConstraint("id", name="pk_firm_setting"),
        sa.UniqueConstraint("firm_id", "id", name="uq_firm_setting_firm_id_id"),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name="fk_firm_setting_firm_id_firm", ondelete="RESTRICT"
        ),
        sa.UniqueConstraint("firm_id", name="uq_firm_setting_firm"),
        sa.CheckConstraint("mapping_threshold BETWEEN 0 AND 1", name="mapping"),
        sa.CheckConstraint(
            "merge_threshold IS NULL OR (mapping_threshold IS NOT NULL "
            "AND merge_threshold BETWEEN mapping_threshold AND 1)",
            name="merge",
        ),
    )
    op.create_table(
        "threshold_merge",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger, nullable=False),
        sa.Column("submission_id", sa.BigInteger, nullable=False),
        sa.Column("left_record_id", sa.BigInteger, nullable=False),
        sa.Column("left_slot", sa.Text, nullable=False),
        sa.Column("right_record_id", sa.BigInteger, nullable=False),
        sa.Column("right_slot", sa.Text, nullable=False),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_threshold_merge"),
        sa.UniqueConstraint("firm_id", "id", name="uq_threshold_merge_firm_id_id"),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name="fk_threshold_merge_firm_id_firm", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "submission_id"],
            ["submission.firm_id", "submission.id"],
            name="fk_threshold_merge_firm_id_submission_id_submission",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "left_record_id"],
            ["source_record.firm_id", "source_record.id"],
            name="fk_threshold_merge_firm_id_left_record_id_source_record",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "right_record_id"],
            ["source_record.firm_id", "source_record.id"],
            name="fk_threshold_merge_firm_id_right_record_id_source_record",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_threshold_merge_firm_id_submission_id",
        "threshold_merge",
        ["firm_id", "submission_id"],
    )
    op.add_column("column_mapping", sa.Column("approved_by", sa.Text))
    op.execute("UPDATE column_mapping SET approved_by = 'person' WHERE status = 'approved'")


def downgrade() -> None:
    op.drop_column("column_mapping", "approved_by")
    op.drop_table("threshold_merge")
    op.drop_table("firm_setting")
