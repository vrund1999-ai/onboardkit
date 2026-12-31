"""An approved mapping can be withdrawn (E27-S2).

Revision ID: 0022_withdrawn_mappings
Revises: 0021_decision_log
"""

from __future__ import annotations

from alembic import op

revision = "0022_withdrawn_mappings"
down_revision = "0021_decision_log"
branch_labels = None
depends_on = None


def _statuses(*names: str) -> None:
    listed = ", ".join(f"'{name}'" for name in names)
    op.drop_constraint(op.f("ck_column_mapping_status"), "column_mapping", type_="check")
    op.create_check_constraint(
        op.f("ck_column_mapping_status"), "column_mapping", f"status IN ({listed})"
    )


def upgrade() -> None:
    _statuses("proposed", "approved", "rejected", "superseded", "withdrawn")


def downgrade() -> None:
    op.execute("UPDATE column_mapping SET status = 'rejected' WHERE status = 'withdrawn'")
    _statuses("proposed", "approved", "rejected", "superseded")
