"""A permanent record of decisions (E25-S1).

Revision ID: 0021_decision_log
Revises: 0020_remembered_mappings
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0021_decision_log"
down_revision = "0020_remembered_mappings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "decision_log",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger, nullable=False),
        sa.Column("submission_id", sa.BigInteger),
        sa.Column(
            "decided_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("reviewer", sa.Text, nullable=False),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("subject", sa.Text, nullable=False),
        sa.Column("reason", sa.Text),
        sa.Column("previous", sa.Text),
        sa.PrimaryKeyConstraint("id", name="pk_decision_log"),
        sa.UniqueConstraint("firm_id", "id", name="uq_decision_log_firm_id_id"),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name="fk_decision_log_firm_id_firm", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "submission_id"],
            ["submission.firm_id", "submission.id"],
            name="fk_decision_log_firm_id_submission_id_submission",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_decision_log_firm_id_id", "decision_log", ["firm_id", "id"])
    op.execute(
        """
        CREATE FUNCTION decision_log_is_permanent() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'the decision log is only ever added to';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER decision_log_permanent BEFORE UPDATE OR DELETE ON decision_log "
        "FOR EACH ROW EXECUTE FUNCTION decision_log_is_permanent()"
    )


def downgrade() -> None:
    op.drop_table("decision_log")
    op.execute("DROP FUNCTION decision_log_is_permanent()")
