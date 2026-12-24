"""Record what a firm submitted: submissions and their files (E10-S1).

Revision ID: 0002_submissions
Revises: 0001_initial_model
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_submissions"
down_revision = "0001_initial_model"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "submission",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=op.f("fk_submission_firm_id_firm"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submission")),
        sa.UniqueConstraint(
            "firm_id", "fingerprint", name=op.f("uq_submission_firm_id_fingerprint")
        ),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_submission_firm_id_id")),
    )
    op.create_table(
        "submission_file",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("submission_id", sa.BigInteger(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("source_system_id", sa.BigInteger(), nullable=True),
        sa.Column("layout", sa.Text(), nullable=True),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "outcome IN ('pending', 'loaded', 'unrecognized', 'unreadable')",
            name=op.f("ck_submission_file_outcome"),
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "source_system_id"],
            ["source_system.firm_id", "source_system.id"],
            name=op.f("fk_submission_file_firm_id_source_system_id_source_system"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "submission_id"],
            ["submission.firm_id", "submission.id"],
            name=op.f("fk_submission_file_firm_id_submission_id_submission"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"],
            ["firm.id"],
            name=op.f("fk_submission_file_firm_id_firm"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submission_file")),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_submission_file_firm_id_id")),
        sa.UniqueConstraint(
            "submission_id", "path", name=op.f("uq_submission_file_submission_id_path")
        ),
    )


def downgrade() -> None:
    op.drop_table("submission_file")
    op.drop_table("submission")
