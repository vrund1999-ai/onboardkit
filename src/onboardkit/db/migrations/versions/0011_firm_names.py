"""One firm per name, ignoring case and repeated spaces (E14-S2).

Names that already collide are not merged: the migration stops and lists them.

Revision ID: 0011_firm_names
Revises: 0010_unused_reason
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from onboardkit.db.migrate import MigrationStoppedError

revision = "0011_firm_names"
down_revision = "0010_unused_reason"
branch_labels = None
depends_on = None

SAME = r"lower(btrim(regexp_replace(name, '\s+', ' ', 'g')))"


def upgrade() -> None:
    collisions = (
        op.get_bind()
        .exec_driver_sql(
            f"SELECT string_agg(quote_literal(name), ', ' ORDER BY id) FROM firm "
            f"GROUP BY {SAME} HAVING count(*) > 1"
        )
        .scalars()
        .all()
    )
    if collisions:
        raise MigrationStoppedError(
            "these firm names differ only in case or spaces: "
            + "; ".join(collisions)
            + ". Nothing was changed. Rename all but one of each in the database, then "
            "upgrade again."
        )
    op.create_index("uq_firm_name_ignoring_case_and_spaces", "firm", [sa.text(SAME)], unique=True)


def downgrade() -> None:
    op.drop_index("uq_firm_name_ignoring_case_and_spaces", table_name="firm")
