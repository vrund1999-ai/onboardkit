"""A firm's order of belief, and how well its sources agreed each time (E34).

Revision ID: 0024_source_rules_and_health
Revises: 0023_exception_log
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0024_source_rules_and_health"
down_revision = "0023_exception_log"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("firm_setting", sa.Column("source_order", sa.Text))
    op.create_table(
        "source_health",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger, nullable=False),
        sa.Column("submission_id", sa.BigInteger, nullable=False),
        sa.Column(
            "measured_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("source_order", sa.Text, nullable=False),
        sa.Column("accounts", sa.Integer, nullable=False),
        sa.Column("agreeing", sa.Integer, nullable=False),
        sa.Column("sources", postgresql.JSONB, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_source_health"),
        sa.UniqueConstraint("firm_id", "id", name="uq_source_health_firm_id_id"),
        sa.UniqueConstraint("firm_id", "submission_id", name="uq_source_health_submission"),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name="fk_source_health_firm_id_firm", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "submission_id"],
            ["submission.firm_id", "submission.id"],
            name="fk_source_health_firm_id_submission_id_submission",
            ondelete="RESTRICT",
        ),
    )


def downgrade() -> None:
    op.drop_table("source_health")
    op.drop_column("firm_setting", "source_order")
