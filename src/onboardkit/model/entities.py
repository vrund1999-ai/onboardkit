"""The entities of the common data model and the facts each one holds.

This is the list described in business terms in ``docs/data-model.md``. Table layouts are built on
it later; here it only says which places exist for a value to land in.
"""

from __future__ import annotations

from types import MappingProxyType

ENTITIES: MappingProxyType[str, tuple[str, ...]] = MappingProxyType(
    {
        "firm": ("name",),
        "household": ("name", "advisor", "alias"),
        "client": (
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
            "alias",
        ),
        "account": (
            "account_number",
            "type",
            "registration_title",
            "status",
            "open_date",
            "owners",
        ),
        "balance": ("amount", "as_of_date", "source"),
        "security": ("identifier", "description", "asset_class"),
        "holding": ("account", "security", "quantity", "value", "as_of_date", "source"),
        "source_record": ("source", "file", "sheet", "row", "original_text", "note"),
    }
)


# The facts an entity cannot do without, as docs/data-model.md lists them. A fact with several
# names is met by any one of them.
REQUIRED: MappingProxyType[str, tuple[tuple[str, ...], ...]] = MappingProxyType(
    {
        "firm": (("name",),),
        "household": (("name",),),
        "client": (("last_name",),),
        "account": (("account_number",), ("type",)),
        "balance": (("amount",), ("as_of_date",), ("source",)),
        "security": (("identifier",),),
        "holding": (("quantity", "value"), ("as_of_date",), ("source",)),
        "source_record": (("source",), ("file",), ("row",)),
    }
)


def has_fact(entity: str, fact: str) -> bool:
    return fact in ENTITIES.get(entity, ())
