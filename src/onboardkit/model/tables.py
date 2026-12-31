"""The common data model as PostgreSQL tables.

Every table belongs to a firm, and references between tables are composite keys that include
``firm_id``, so the database itself refuses a row that points into another firm.

Facts stay nullable even where ``docs/data-model.md`` calls them required: an incomplete row is
still loaded and the gap is reported, not rejected. What is required here is what a row cannot
exist without: its firm, and what it is attached to.

A change to this file needs a new migration; a test compares the two.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    ColumnElement,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    MetaData,
    Numeric,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
    false,
    func,
    literal_column,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB

SOURCE_KINDS = ("custodian", "crm", "book_of_business")
FILE_OUTCOMES = ("pending", "loaded", "unrecognized", "unreadable")
ROW_ROLES = ("preamble", "header", "data", "blank", "trailer", "ignored")
ALIAS_TARGETS = ("household", "client", "account", "security")
ORIGIN_TARGETS = ("household", "client", "account", "balance", "security", "holding")
MATCH_KINDS = ("person", "household")
VERDICTS = ("match", "uncertain", "different")

MONEY = Numeric(18, 2)
QUANTITY = Numeric(18, 6)

metadata = MetaData(
    naming_convention={
        "pk": "pk_%(table_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
    }
)


def _id() -> Column[int]:
    return Column("id", BigInteger, Identity(always=False), primary_key=True)


def _firm_id() -> Column[int]:
    return Column("firm_id", BigInteger, ForeignKey("firm.id", ondelete="RESTRICT"), nullable=False)


def _reference(column: str, table: str) -> ForeignKeyConstraint:
    """A reference that can only be satisfied by a row of the same firm."""
    return ForeignKeyConstraint(
        ["firm_id", column], [f"{table}.firm_id", f"{table}.id"], ondelete="RESTRICT"
    )


def _referable() -> UniqueConstraint:
    """The key that firm-scoped references point at; it also indexes ``firm_id``."""
    return UniqueConstraint("firm_id", "id")


def _exactly_one(targets: tuple[str, ...]) -> CheckConstraint:
    columns = ", ".join(f"{target}_id" for target in targets)
    return CheckConstraint(f"num_nonnulls({columns}) = 1", name="one_target")


firm = Table(
    "firm",
    metadata,
    _id(),
    Column("name", Text, nullable=False),
    UniqueConstraint("name"),
)


def same_name(name: Any) -> ColumnElement[str]:
    """A firm name as it is compared: ignoring case and repeated or surrounding spaces."""
    # Literals, not parameters, so that a query matches the expression the index holds.
    spaces: ColumnElement[str] = literal_column(r"'\s+'")
    space: ColumnElement[str] = literal_column("' '")
    every: ColumnElement[str] = literal_column("'g'")
    return func.lower(func.btrim(func.regexp_replace(name, spaces, space, every)))


Index("uq_firm_name_ignoring_case_and_spaces", same_name(firm.c.name), unique=True)

source_system = Table(
    "source_system",
    metadata,
    _id(),
    _firm_id(),
    Column("kind", Text, nullable=False),
    Column("name", Text, nullable=False),
    _referable(),
    UniqueConstraint("firm_id", "name"),
    CheckConstraint(f"kind IN {SOURCE_KINDS!r}", name="kind"),
)

household = Table(
    "household",
    metadata,
    _id(),
    _firm_id(),
    Column("name", Text),
    Column("advisor", Text),
    _referable(),
)

client = Table(
    "client",
    metadata,
    _id(),
    _firm_id(),
    Column("household_id", BigInteger),
    Column("first_name", Text),
    Column("last_name", Text),
    Column("suffix", Text),
    Column("date_of_birth", Date),
    Column("email", Text),
    Column("phone", Text),
    Column("address_street", Text),
    Column("address_city", Text),
    Column("address_state", Text),
    Column("address_postal_code", Text),
    Column("tax_id_last4", Text),
    Column("household_role", Text),
    Column("client_since", Date),
    _referable(),
    _reference("household_id", "household"),
)

account = Table(
    "account",
    metadata,
    _id(),
    _firm_id(),
    Column("account_number", Text),
    Column("type", Text),
    Column("registration_title", Text),
    Column("status", Text),
    Column("open_date", Date),
    _referable(),
    UniqueConstraint("firm_id", "account_number"),
)

account_owner = Table(
    "account_owner",
    metadata,
    _firm_id(),
    Column("account_id", BigInteger, nullable=False),
    Column("client_id", BigInteger, nullable=False),
    PrimaryKeyConstraint("account_id", "client_id"),
    _reference("account_id", "account"),
    _reference("client_id", "client"),
    Index(None, "firm_id"),
)

balance = Table(
    "balance",
    metadata,
    _id(),
    _firm_id(),
    Column("account_id", BigInteger, nullable=False),
    Column("source_system_id", BigInteger, nullable=False),
    Column("amount", MONEY),
    Column("as_of_date", Date),
    _referable(),
    _reference("account_id", "account"),
    _reference("source_system_id", "source_system"),
    Index(None, "firm_id", "account_id"),
)

security = Table(
    "security",
    metadata,
    _id(),
    _firm_id(),
    Column("identifier", Text),
    Column("description", Text),
    Column("asset_class", Text),
    _referable(),
)

holding = Table(
    "holding",
    metadata,
    _id(),
    _firm_id(),
    Column("account_id", BigInteger, nullable=False),
    Column("security_id", BigInteger, nullable=False),
    Column("source_system_id", BigInteger, nullable=False),
    Column("quantity", QUANTITY),
    Column("value", MONEY),
    Column("as_of_date", Date),
    _referable(),
    _reference("account_id", "account"),
    _reference("security_id", "security"),
    _reference("source_system_id", "source_system"),
    Index(None, "firm_id", "account_id"),
)

source_record = Table(
    "source_record",
    metadata,
    _id(),
    _firm_id(),
    Column("source_system_id", BigInteger, nullable=False),
    Column("file", Text, nullable=False),
    Column("sheet", Text),
    Column("row_number", Integer, nullable=False),
    Column("raw_text", Text),
    Column("note", Text),
    Column("submission_file_id", BigInteger, nullable=False),
    # What the row is (E11); empty when the file has no recognized layout.
    Column("role", Text),
    Column("role_reason", Text),
    # Values carried down from a row above (E11): header to {"value", "from_row"}.
    Column("filled", JSONB(none_as_null=True)),
    # Clean values of a data row (E12): header to {"value", "changed", "flags"}.
    Column("standardized", JSONB(none_as_null=True)),
    # Why the last build could not use all of the row (E13-S3).
    Column("unused_reason", Text),
    # The first row with the same key, for a row left out as its repeat (E15-S2).
    Column("repeat_of_id", BigInteger),
    CheckConstraint(f"role IN {ROW_ROLES!r}", name="role"),
    _referable(),
    _reference("source_system_id", "source_system"),
    _reference("submission_file_id", "submission_file"),
    _reference("repeat_of_id", "source_record"),
    Index(None, "firm_id", "submission_file_id"),
)

submission = Table(
    "submission",
    metadata,
    _id(),
    _firm_id(),
    Column("fingerprint", Text, nullable=False),
    # Whether the firm's model was last built from this submission (E15-S1).
    Column("in_model", Boolean, nullable=False, server_default=false()),
    _referable(),
    UniqueConstraint("firm_id", "fingerprint"),
)

submission_file = Table(
    "submission_file",
    metadata,
    _id(),
    _firm_id(),
    Column("submission_id", BigInteger, nullable=False),
    Column("path", Text, nullable=False),
    Column("sha256", Text, nullable=False),
    Column("size_bytes", BigInteger, nullable=False),
    Column("source_system_id", BigInteger),
    Column("layout", Text),
    Column("encoding", Text),  # how a text file was decoded
    Column("outcome", Text, nullable=False),
    Column("detail", Text),
    _referable(),
    UniqueConstraint("submission_id", "path"),
    _reference("submission_id", "submission"),
    _reference("source_system_id", "source_system"),
    CheckConstraint(f"outcome IN {FILE_OUTCOMES!r}", name="outcome"),
)

# Each source's own key for an entity (a custodian account number, a CRM contact id).
alias = Table(
    "alias",
    metadata,
    _id(),
    _firm_id(),
    Column("source_system_id", BigInteger, nullable=False),
    Column("source_key", Text, nullable=False),
    *(Column(f"{target}_id", BigInteger) for target in ALIAS_TARGETS),
    _referable(),
    _reference("source_system_id", "source_system"),
    *(_reference(f"{target}_id", target) for target in ALIAS_TARGETS),
    _exactly_one(ALIAS_TARGETS),
    Index(None, "firm_id", "source_key"),
)

# Where a stored value came from: the cell, and the text it was before standardizing (E13).
value_origin = Table(
    "value_origin",
    metadata,
    _id(),
    _firm_id(),
    Column("source_record_id", BigInteger, nullable=False),
    Column("fact", Text, nullable=False),
    Column("original_value", Text),
    # The header of the cell in that row; empty for the report date line above the header.
    Column("column_name", Text),
    # False for a cell that also states the fact when another source's cell was taken.
    Column("chosen", Boolean, nullable=False, server_default=true()),
    *(Column(f"{target}_id", BigInteger) for target in ORIGIN_TARGETS),
    _referable(),
    _reference("source_record_id", "source_record"),
    *(_reference(f"{target}_id", target) for target in ORIGIN_TARGETS),
    _exactly_one(ORIGIN_TARGETS),
    Index(None, "firm_id", "source_record_id"),
    *(Index(None, "firm_id", f"{target}_id") for target in ORIGIN_TARGETS),
)


# Pairs of mentions compared by matching (E20). A mention is a source record and a slot in its
# row, never a model id: rebuilding the model replaces its entities.
match_candidate = Table(
    "match_candidate",
    metadata,
    _id(),
    _firm_id(),
    Column("submission_id", BigInteger, nullable=False),
    Column("kind", Text, nullable=False),
    Column("left_record_id", BigInteger, nullable=False),
    Column("left_slot", Text, nullable=False),
    Column("right_record_id", BigInteger, nullable=False),
    Column("right_slot", Text, nullable=False),
    Column("rule", Text, nullable=False),
    Column("verdict", Text, nullable=False),
    Column("confidence", Numeric(3, 2), nullable=False),
    # Whether the two ended in one group; a match can be kept out by strong evidence elsewhere.
    Column("same_group", Boolean, nullable=False),
    _referable(),
    _reference("submission_id", "submission"),
    _reference("left_record_id", "source_record"),
    _reference("right_record_id", "source_record"),
    CheckConstraint(f"kind IN {MATCH_KINDS!r}", name="kind"),
    CheckConstraint(f"verdict IN {VERDICTS!r}", name="verdict"),
    Index(None, "firm_id", "submission_id"),
)

match_evidence = Table(
    "match_evidence",
    metadata,
    _id(),
    _firm_id(),
    Column("candidate_id", BigInteger, nullable=False),
    Column("fact", Text, nullable=False),
    Column("finding", Text, nullable=False),
    Column("supports", Boolean, nullable=False),
    Column("strong", Boolean, nullable=False),
    _referable(),
    _reference("candidate_id", "match_candidate"),
    Index(None, "firm_id", "candidate_id"),
)


# What the AI service said about an uncertain pair (E21). A note for a person; it decides nothing.
match_suggestion = Table(
    "match_suggestion",
    metadata,
    _id(),
    _firm_id(),
    Column("candidate_id", BigInteger, nullable=False),
    Column("answer", Text, nullable=False),
    Column("confidence", Numeric(3, 2), nullable=False),
    Column("reason", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    _referable(),
    _reference("candidate_id", "match_candidate"),
    CheckConstraint("answer IN ('same', 'different', 'unsure')", name="answer"),
    Index(None, "firm_id", "candidate_id"),
)


# What a person said about two mentions (E22). It names them by row and slot, which stay the same
# when a submission is matched again; candidates do not.
decision_log = Table(
    "decision_log",
    metadata,
    _id(),
    _firm_id(),
    Column("submission_id", BigInteger),
    Column("decided_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("reviewer", Text, nullable=False),
    Column("action", Text, nullable=False),
    Column("subject", Text, nullable=False),
    Column("reason", Text),
    Column("previous", Text),  # the decision this one replaced
    _referable(),
    _reference("submission_id", "submission"),
    Index(None, "firm_id", "id"),
)


# What was done about an exception, only ever added to (E33-S2).
exception_log = Table(
    "exception_log",
    metadata,
    _id(),
    _firm_id(),
    Column("submission_id", BigInteger, nullable=False),
    Column("made_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("reviewer", Text, nullable=False),
    Column("action", Text, nullable=False),
    Column("account_number", Text, nullable=False),
    Column("field", Text, nullable=False),
    Column("source", Text, nullable=False),
    Column("detail", Text),
    Column("believed_value", Text, nullable=False),
    Column("value", Text, nullable=False),
    CheckConstraint(
        "action IN ('assigned', 'noted', 'accepted', 'fixed', 'reopened')", name="action"
    ),
    _referable(),
    _reference("submission_id", "submission"),
    Index(None, "firm_id", "id"),
)


match_decision = Table(
    "match_decision",
    metadata,
    _id(),
    _firm_id(),
    Column("submission_id", BigInteger, nullable=False),
    Column("kind", Text, nullable=False),
    Column("left_record_id", BigInteger, nullable=False),
    Column("left_slot", Text, nullable=False),
    Column("right_record_id", BigInteger, nullable=False),
    Column("right_slot", Text, nullable=False),
    Column("decision", Text, nullable=False),
    Column("decided_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    _referable(),
    _reference("submission_id", "submission"),
    _reference("left_record_id", "source_record"),
    _reference("right_record_id", "source_record"),
    UniqueConstraint(
        "firm_id",
        "left_record_id",
        "left_slot",
        "right_record_id",
        "right_slot",
        name="uq_match_decision_pair",
    ),
    CheckConstraint(f"kind IN {MATCH_KINDS!r}", name="kind"),
    CheckConstraint("decision IN ('approved', 'rejected')", name="decision"),
    Index(None, "firm_id", "submission_id"),
)


# What a firm lets happen without a person (E22-S3). Unset means nothing does.
firm_setting = Table(
    "firm_setting",
    metadata,
    _id(),
    _firm_id(),
    Column("mapping_threshold", Numeric(3, 2)),
    Column("merge_threshold", Numeric(3, 2)),
    # Whom to believe, first to last, comma separated; empty means the default (E34-S1).
    Column("source_order", Text),
    _referable(),
    UniqueConstraint("firm_id", name="uq_firm_setting_firm"),
    CheckConstraint("mapping_threshold BETWEEN 0 AND 1", name="mapping"),
    # A merge is harder to take back, so its threshold is never the lower one.
    CheckConstraint(
        "merge_threshold IS NULL OR (mapping_threshold IS NOT NULL "
        "AND merge_threshold BETWEEN mapping_threshold AND 1)",
        name="merge",
    ),
)


# How well the sources agreed the last time the model was built from each submission (E34-S2).
source_health = Table(
    "source_health",
    metadata,
    _id(),
    _firm_id(),
    Column("submission_id", BigInteger, nullable=False),
    Column("measured_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("source_order", Text, nullable=False),
    Column("accounts", Integer, nullable=False),
    Column("agreeing", Integer, nullable=False),
    Column("sources", JSONB, nullable=False),
    _referable(),
    UniqueConstraint("firm_id", "submission_id", name="uq_source_health_submission"),
    _reference("submission_id", "submission"),
)


# The pairs the last build of the model applied because of a threshold, not a person (E22-S3).
threshold_merge = Table(
    "threshold_merge",
    metadata,
    _id(),
    _firm_id(),
    Column("submission_id", BigInteger, nullable=False),
    Column("left_record_id", BigInteger, nullable=False),
    Column("left_slot", Text, nullable=False),
    Column("right_record_id", BigInteger, nullable=False),
    Column("right_slot", Text, nullable=False),
    Column("confidence", Numeric(3, 2), nullable=False),
    _referable(),
    _reference("submission_id", "submission"),
    _reference("left_record_id", "source_record"),
    _reference("right_record_id", "source_record"),
    Index(None, "firm_id", "submission_id"),
)


# Every exchange with the AI service (E18): what was asked, what came back, and what it cost.
ai_exchange = Table(
    "ai_exchange",
    metadata,
    _id(),
    _firm_id(),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("mode", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("request", JSONB, nullable=False),
    Column("outcome", Text, nullable=False),
    Column("answer", JSONB(none_as_null=True)),
    Column("error", Text),
    Column("api_request", Text),
    Column("input_tokens", Integer),
    Column("output_tokens", Integer),
    _referable(),
    CheckConstraint("mode IN ('live', 'record', 'replay')", name="mode"),
)


# What the columns of a file no layout matched stand for (E19). Only an approved one is applied.
column_mapping = Table(
    "column_mapping",
    metadata,
    _id(),
    _firm_id(),
    Column("submission_file_id", BigInteger, nullable=False),
    Column("layout", Text, nullable=False),
    Column("columns", JSONB, nullable=False),
    Column("origin", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("decided_at", DateTime(timezone=True)),
    Column("approved_by", Text),  # "person" or "threshold", once approved
    _referable(),
    _reference("submission_file_id", "submission_file"),
    CheckConstraint("origin IN ('hand', 'service', 'remembered')", name="origin"),
    CheckConstraint(
        "status IN ('proposed', 'approved', 'rejected', 'superseded', 'withdrawn')", name="status"
    ),
    Index(None, "firm_id", "submission_file_id"),
)


def _columns(entity: str, *facts: str) -> dict[tuple[str, str], tuple[str, str]]:
    return {(entity, fact): (entity, fact) for fact in facts}


# Where each fact of ``entities.py`` is stored, as (table, column).
FACT_COLUMNS: MappingProxyType[tuple[str, str], tuple[str, str]] = MappingProxyType(
    {
        **_columns("firm", "name"),
        **_columns("household", "name", "advisor"),
        ("household", "alias"): ("alias", "household_id"),
        **_columns(
            "client",
            "first_name",
            "last_name",
            "suffix",
            "date_of_birth",
            "email",
            "phone",
            "address_street",
            "address_city",
            "address_state",
            "address_postal_code",
            "tax_id_last4",
            "household_role",
            "client_since",
        ),
        ("client", "alias"): ("alias", "client_id"),
        **_columns(
            "account", "account_number", "type", "registration_title", "status", "open_date"
        ),
        ("account", "owners"): ("account_owner", "client_id"),
        **_columns("balance", "amount", "as_of_date"),
        ("balance", "source"): ("balance", "source_system_id"),
        **_columns("security", "identifier", "description", "asset_class"),
        ("holding", "account"): ("holding", "account_id"),
        ("holding", "security"): ("holding", "security_id"),
        **_columns("holding", "quantity", "value", "as_of_date"),
        ("holding", "source"): ("holding", "source_system_id"),
        ("source_record", "source"): ("source_record", "source_system_id"),
        **_columns("source_record", "file", "sheet", "note"),
        ("source_record", "row"): ("source_record", "row_number"),
        ("source_record", "original_text"): ("source_record", "raw_text"),
    }
)
