"""Keep the cells that also state a fact, marked as not the one taken (E13-S2).

Revision ID: 0009_origin_chosen
Revises: 0008_origin_cells
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0009_origin_chosen"
down_revision = "0008_origin_cells"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "value_origin",
        sa.Column("chosen", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    # Before this, a row here meant that the fact was taken from that cell.
    op.execute("DELETE FROM value_origin WHERE NOT chosen")
    op.drop_column("value_origin", "chosen")
