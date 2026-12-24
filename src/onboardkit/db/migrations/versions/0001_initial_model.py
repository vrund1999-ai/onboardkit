"""The first version of the common data model: tables only, no data.

Revision ID: 0001_initial_model
Revises:
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial_model"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "firm",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_firm")),
        sa.UniqueConstraint("name", name=op.f("uq_firm_name")),
    )
    op.create_table(
        "account",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("account_number", sa.Text(), nullable=True),
        sa.Column("type", sa.Text(), nullable=True),
        sa.Column("registration_title", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("open_date", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=op.f("fk_account_firm_id_firm"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_account")),
        sa.UniqueConstraint(
            "firm_id", "account_number", name=op.f("uq_account_firm_id_account_number")
        ),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_account_firm_id_id")),
    )
    op.create_table(
        "household",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("advisor", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=op.f("fk_household_firm_id_firm"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_household")),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_household_firm_id_id")),
    )
    op.create_table(
        "security",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("identifier", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("asset_class", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=op.f("fk_security_firm_id_firm"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_security")),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_security_firm_id_id")),
    )
    op.create_table(
        "source_system",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('custodian', 'crm', 'book_of_business')", name=op.f("ck_source_system_kind")
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"],
            ["firm.id"],
            name=op.f("fk_source_system_firm_id_firm"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_system")),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_source_system_firm_id_id")),
        sa.UniqueConstraint("firm_id", "name", name=op.f("uq_source_system_firm_id_name")),
    )
    op.create_table(
        "balance",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("source_system_id", sa.BigInteger(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("as_of_date", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["firm_id", "account_id"],
            ["account.firm_id", "account.id"],
            name=op.f("fk_balance_firm_id_account_id_account"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "source_system_id"],
            ["source_system.firm_id", "source_system.id"],
            name=op.f("fk_balance_firm_id_source_system_id_source_system"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=op.f("fk_balance_firm_id_firm"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_balance")),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_balance_firm_id_id")),
    )
    op.create_table(
        "client",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("household_id", sa.BigInteger(), nullable=True),
        sa.Column("first_name", sa.Text(), nullable=True),
        sa.Column("last_name", sa.Text(), nullable=True),
        sa.Column("suffix", sa.Text(), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("address_street", sa.Text(), nullable=True),
        sa.Column("address_city", sa.Text(), nullable=True),
        sa.Column("address_state", sa.Text(), nullable=True),
        sa.Column("address_postal_code", sa.Text(), nullable=True),
        sa.Column("tax_id_last4", sa.Text(), nullable=True),
        sa.Column("household_role", sa.Text(), nullable=True),
        sa.Column("client_since", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["firm_id", "household_id"],
            ["household.firm_id", "household.id"],
            name=op.f("fk_client_firm_id_household_id_household"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=op.f("fk_client_firm_id_firm"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_client")),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_client_firm_id_id")),
    )
    op.create_table(
        "holding",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("security_id", sa.BigInteger(), nullable=False),
        sa.Column("source_system_id", sa.BigInteger(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("value", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("as_of_date", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["firm_id", "account_id"],
            ["account.firm_id", "account.id"],
            name=op.f("fk_holding_firm_id_account_id_account"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "security_id"],
            ["security.firm_id", "security.id"],
            name=op.f("fk_holding_firm_id_security_id_security"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "source_system_id"],
            ["source_system.firm_id", "source_system.id"],
            name=op.f("fk_holding_firm_id_source_system_id_source_system"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=op.f("fk_holding_firm_id_firm"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_holding")),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_holding_firm_id_id")),
    )
    op.create_table(
        "source_record",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("source_system_id", sa.BigInteger(), nullable=False),
        sa.Column("file", sa.Text(), nullable=False),
        sa.Column("sheet", sa.Text(), nullable=True),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["firm_id", "source_system_id"],
            ["source_system.firm_id", "source_system.id"],
            name=op.f("fk_source_record_firm_id_source_system_id_source_system"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"],
            ["firm.id"],
            name=op.f("fk_source_record_firm_id_firm"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_record")),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_source_record_firm_id_id")),
    )
    op.create_table(
        "account_owner",
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("client_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["firm_id", "account_id"],
            ["account.firm_id", "account.id"],
            name=op.f("fk_account_owner_firm_id_account_id_account"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "client_id"],
            ["client.firm_id", "client.id"],
            name=op.f("fk_account_owner_firm_id_client_id_client"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"],
            ["firm.id"],
            name=op.f("fk_account_owner_firm_id_firm"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("account_id", "client_id", name=op.f("pk_account_owner")),
    )
    op.create_index(op.f("ix_account_owner_firm_id"), "account_owner", ["firm_id"], unique=False)
    op.create_table(
        "alias",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("source_system_id", sa.BigInteger(), nullable=False),
        sa.Column("source_key", sa.Text(), nullable=False),
        sa.Column("household_id", sa.BigInteger(), nullable=True),
        sa.Column("client_id", sa.BigInteger(), nullable=True),
        sa.Column("account_id", sa.BigInteger(), nullable=True),
        sa.Column("security_id", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "num_nonnulls(household_id, client_id, account_id, security_id) = 1",
            name=op.f("ck_alias_one_target"),
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "account_id"],
            ["account.firm_id", "account.id"],
            name=op.f("fk_alias_firm_id_account_id_account"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "client_id"],
            ["client.firm_id", "client.id"],
            name=op.f("fk_alias_firm_id_client_id_client"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "household_id"],
            ["household.firm_id", "household.id"],
            name=op.f("fk_alias_firm_id_household_id_household"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "security_id"],
            ["security.firm_id", "security.id"],
            name=op.f("fk_alias_firm_id_security_id_security"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "source_system_id"],
            ["source_system.firm_id", "source_system.id"],
            name=op.f("fk_alias_firm_id_source_system_id_source_system"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=op.f("fk_alias_firm_id_firm"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alias")),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_alias_firm_id_id")),
    )
    op.create_table(
        "value_origin",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("firm_id", sa.BigInteger(), nullable=False),
        sa.Column("source_record_id", sa.BigInteger(), nullable=False),
        sa.Column("fact", sa.Text(), nullable=False),
        sa.Column("original_value", sa.Text(), nullable=True),
        sa.Column("household_id", sa.BigInteger(), nullable=True),
        sa.Column("client_id", sa.BigInteger(), nullable=True),
        sa.Column("account_id", sa.BigInteger(), nullable=True),
        sa.Column("balance_id", sa.BigInteger(), nullable=True),
        sa.Column("security_id", sa.BigInteger(), nullable=True),
        sa.Column("holding_id", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "num_nonnulls(household_id, client_id, account_id, "
            "balance_id, security_id, holding_id) = 1",
            name=op.f("ck_value_origin_one_target"),
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "account_id"],
            ["account.firm_id", "account.id"],
            name=op.f("fk_value_origin_firm_id_account_id_account"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "balance_id"],
            ["balance.firm_id", "balance.id"],
            name=op.f("fk_value_origin_firm_id_balance_id_balance"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "client_id"],
            ["client.firm_id", "client.id"],
            name=op.f("fk_value_origin_firm_id_client_id_client"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "holding_id"],
            ["holding.firm_id", "holding.id"],
            name=op.f("fk_value_origin_firm_id_holding_id_holding"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "household_id"],
            ["household.firm_id", "household.id"],
            name=op.f("fk_value_origin_firm_id_household_id_household"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "security_id"],
            ["security.firm_id", "security.id"],
            name=op.f("fk_value_origin_firm_id_security_id_security"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id", "source_record_id"],
            ["source_record.firm_id", "source_record.id"],
            name=op.f("fk_value_origin_firm_id_source_record_id_source_record"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["firm_id"], ["firm.id"], name=op.f("fk_value_origin_firm_id_firm"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_value_origin")),
        sa.UniqueConstraint("firm_id", "id", name=op.f("uq_value_origin_firm_id_id")),
    )


def downgrade() -> None:
    op.drop_table("value_origin")
    op.drop_table("alias")
    op.drop_index(op.f("ix_account_owner_firm_id"), table_name="account_owner")
    op.drop_table("account_owner")
    op.drop_table("source_record")
    op.drop_table("holding")
    op.drop_table("client")
    op.drop_table("balance")
    op.drop_table("source_system")
    op.drop_table("security")
    op.drop_table("household")
    op.drop_table("account")
    op.drop_table("firm")
