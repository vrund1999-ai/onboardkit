"""Every exchange with the AI service (E18-S3).

Revision ID: 0015_ai_exchange
Revises: 0014_match_candidates
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0015_ai_exchange"
down_revision = "0014_match_candidates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    table = "ai_exchange"
    op.create_table(
        table,
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("mode", sa.Text, nullable=False),
        sa.Column("model", sa.Text, nullable=False),
        sa.Column("request", JSONB, nullable=False),
        sa.Column("outcome", sa.Text, nullable=False),
        sa.Column("answer", JSONB),
        sa.Column("error", sa.Text),
        sa.Column("api_request", sa.Text),
        sa.Column("input_tokens", sa.Integer),
        sa.Column("output_tokens", sa.Integer),
        sa.PrimaryKeyConstraint("id", name=f"pk_{table}"),
        sa.UniqueConstraint("firm_id", "id", name=f"uq_{table}_firm_id_id"),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=f"fk_{table}_firm_id_firm", ondelete="RESTRICT"
        ),
        sa.CheckConstraint("mode IN ('live', 'record', 'replay')", name="mode"),
    )


def downgrade() -> None:
    op.drop_table("ai_exchange")
