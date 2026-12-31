"""A permanent record of what was done about exceptions (E33-S2).

Revision ID: 0023_exception_log
Revises: 0022_withdrawn_mappings
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0023_exception_log"
down_revision = "0022_withdrawn_mappings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "exception_log",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger, nullable=False),
        sa.Column("submission_id", sa.BigInteger, nullable=False),
        sa.Column(
            "made_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("reviewer", sa.Text, nullable=False),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("account_number", sa.Text, nullable=False),
        sa.Column("field", sa.Text, nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("detail", sa.Text),
        sa.Column("believed_value", sa.Text, nullable=False),
        sa.Column("value", sa.Text, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_exception_log"),
        sa.UniqueConstraint("firm_id", "id", name="uq_exception_log_firm_id_id"),
        sa.CheckConstraint(
            "action IN ('assigned', 'noted', 'accepted', 'fixed', 'reopened')",
            name="action",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name="fk_exception_log_firm_id_firm", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "submission_id"],
            ["submission.firm_id", "submission.id"],
            name="fk_exception_log_firm_id_submission_id_submission",
            ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_exception_log_firm_id_id", "exception_log", ["firm_id", "id"])
    op.execute(
        """
        CREATE FUNCTION exception_log_is_permanent() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'the exception log is only ever added to';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER exception_log_permanent BEFORE UPDATE OR DELETE ON exception_log "
        "FOR EACH ROW EXECUTE FUNCTION exception_log_is_permanent()"
    )


def downgrade() -> None:
    op.drop_table("exception_log")
    op.execute("DROP FUNCTION exception_log_is_permanent()")
