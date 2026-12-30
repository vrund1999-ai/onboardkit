"""What the AI service said about an uncertain pair (E21-S1).

Revision ID: 0017_match_suggestion
Revises: 0016_column_mapping
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017_match_suggestion"
down_revision = "0016_column_mapping"
branch_labels = None
depends_on = None


def upgrade() -> None:
    table = "match_suggestion"
    op.create_table(
        table,
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger, nullable=False),
        sa.Column("candidate_id", sa.BigInteger, nullable=False),
        sa.Column("answer", sa.Text, nullable=False),
        sa.Column("confidence", sa.Numeric(3, 2), nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id", name=f"pk_{table}"),
        sa.UniqueConstraint("firm_id", "id", name=f"uq_{table}_firm_id_id"),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=f"fk_{table}_firm_id_firm", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "candidate_id"],
            ["match_candidate.firm_id", "match_candidate.id"],
            name=f"fk_{table}_firm_id_candidate_id_match_candidate",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("answer IN ('same', 'different', 'unsure')", name="answer"),
    )
    op.create_index(f"ix_{table}_firm_id_candidate_id", table, ["firm_id", "candidate_id"])


def downgrade() -> None:
    op.drop_table("match_suggestion")
