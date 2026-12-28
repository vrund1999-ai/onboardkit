"""Name the column of every origin and index the lineage lookups (E13-S1).

Origins stored before this have no column until their model is built again.

Revision ID: 0008_origin_cells
Revises: 0007_standardized
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008_origin_cells"
down_revision = "0007_standardized"
branch_labels = None
depends_on = None

INDEXES = (
    ("alias", "source_key"),
    ("balance", "account_id"),
    ("holding", "account_id"),
    ("value_origin", "source_record_id"),
    ("value_origin", "household_id"),
    ("value_origin", "client_id"),
    ("value_origin", "account_id"),
    ("value_origin", "balance_id"),
    ("value_origin", "security_id"),
    ("value_origin", "holding_id"),
)


def upgrade() -> None:
    op.add_column("value_origin", sa.Column("column_name", sa.Text(), nullable=True))
    for table, column in INDEXES:
        op.create_index(f"ix_{table}_firm_id_{column}", table, ["firm_id", column])


def downgrade() -> None:
    for table, column in reversed(INDEXES):
        op.drop_index(f"ix_{table}_firm_id_{column}", table_name=table)
    op.drop_column("value_origin", "column_name")
