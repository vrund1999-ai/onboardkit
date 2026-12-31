"""A mapping may be proposed because it was confirmed before (E23-S1).

Revision ID: 0020_remembered_mappings
Revises: 0019_thresholds
"""

from __future__ import annotations

from alembic import op

revision = "0020_remembered_mappings"
down_revision = "0019_thresholds"
branch_labels = None
depends_on = None


def _origins(*names: str) -> None:
    listed = ", ".join(f"'{name}'" for name in names)
    op.drop_constraint(op.f("ck_column_mapping_origin"), "column_mapping", type_="check")
    op.create_check_constraint(
        op.f("ck_column_mapping_origin"), "column_mapping", f"origin IN ({listed})"
    )


def upgrade() -> None:
    _origins("hand", "service", "remembered")


def downgrade() -> None:
    op.execute("UPDATE column_mapping SET origin = 'hand' WHERE origin = 'remembered'")
    _origins("hand", "service")
