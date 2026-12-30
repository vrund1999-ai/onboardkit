"""Shared row model, source profile, and exporter protocol.

Nothing here knows about a particular source: each source supplies a ``SourceProfile`` and a
projection from the truth, and the framework handles formatting, writing, and locating rows.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from onboardkit.datagen.rng import derive_rng
from onboardkit.datagen.sources.concepts import load_concepts
from onboardkit.datagen.sources.formatters import FORMATTERS
from onboardkit.datagen.truth.model import TruthFirm


@dataclass(frozen=True)
class TruthRefs:
    """Which truth entities a row stands for. Never written to an export."""

    person_ids: tuple[str, ...] = ()
    household_id: str | None = None
    account_id: str | None = None
    # A position row stands for one holding. It carries no account reference on purpose:
    # it is not a record of the account itself, so it must not join the account's group.
    holding_id: str | None = None


@dataclass(frozen=True)
class RawText:
    """A value already written as text. Writers emit ``text`` verbatim, skipping the formatter.

    ``original`` is the typed value it replaced, so answer keys know the true value.
    """

    text: str
    original: Any


@dataclass
class SourceRow:
    """One row of one table of one source, before formatting.

    ``values`` is keyed by concept id and holds typed values (``date``, ``Decimal``, ``str``,
    ``NameParts`` from the formatters module) so that mess can reason about real dates and amounts.
    """

    row_uid: str  # stable per dataset, for example "<source>:<table>:000123"
    source: str
    table: str
    values: dict[str, Any]
    refs: TruthRefs = field(default_factory=TruthRefs)


@dataclass(frozen=True)
class RowLocator:
    """Where a row landed, as a person opening the file would count it (1-based)."""

    file: str
    sheet: str | None
    row_number: int


@dataclass(frozen=True)
class SheetInfo:
    """One sheet of a workbook export. ``table`` is None for a sheet with no table (a summary);
    ``headers`` then lists that sheet's own column headers."""

    sheet: str
    table: str | None
    header_row: int
    headers: tuple[str, ...] = ()


@dataclass
class WriteResult:
    files: list[Path] = field(default_factory=list)
    locators: dict[str, RowLocator] = field(default_factory=dict)


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ColumnSpec(_Frozen):
    concept: str  # must exist in concepts.yaml
    header: str  # header text as the source writes it
    formatter: str = "passthrough"
    options: dict[str, Any] = Field(default_factory=dict)


FillerKind = Literal["code", "flag", "initials", "sequence", "date"]
_LETTERS = "ABCDEFGHJKLMNPRSTUVWXYZ"


class FillerColumn(_Frozen):
    """A column that means nothing to the model (E17-S2). It is not a concept."""

    header: str
    kind: FillerKind
    position: int = Field(ge=0)  # 0-based place in the written file
    seed: int
    stream: str  # the file it is in, so that each file has its own values

    def value(self, row_uid: str) -> str:
        """The cell of one row, from a random stream no real value uses."""
        rng = derive_rng(self.seed, "filler", self.stream, self.header, row_uid)
        if self.kind == "code":
            return f"{rng.choice(_LETTERS)}{rng.choice(_LETTERS)}-{rng.randrange(100, 1000)}"
        if self.kind == "flag":
            return rng.choice("YN")
        if self.kind == "initials":
            return rng.choice(_LETTERS) + rng.choice(_LETTERS)
        if self.kind == "sequence":
            return str(rng.randrange(10_000, 100_000))
        return f"{date(2020, 1, 1) + timedelta(days=rng.randrange(2000)):%m/%d/%Y}"


class TableSpec(_Frozen):
    name: str
    file_name: str
    sheet_name: str | None = None  # spreadsheets only
    columns: list[ColumnSpec] = Field(min_length=1)
    preamble: list[str] = Field(default_factory=list)  # raw lines before the header
    trailer: list[str] = Field(default_factory=list)  # raw lines after the last row
    fillers: list[FillerColumn] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_columns(self) -> TableSpec:
        # A concept may appear twice only with different options (for example owner 1 and 2).
        keys = [(c.concept, repr(sorted(c.options.items()))) for c in self.columns]
        headers = [c.header for c in self.layout()]
        if len(set(keys)) != len(keys):
            raise ValueError(f"table {self.name!r} repeats a concept with the same options")
        if len(set(headers)) != len(headers):
            raise ValueError(f"table {self.name!r} repeats a header")
        return self

    def layout(self) -> list[ColumnSpec | FillerColumn]:
        """Every column of the written file in its order, fillers among the real ones."""
        found: list[ColumnSpec | FillerColumn] = list(self.columns)
        for filler in sorted(self.fillers, key=lambda f: f.position):
            found.insert(filler.position, filler)
        return found

    @property
    def header_line(self) -> int:
        """1-based line number of the header row."""
        return len(self.preamble) + 1


class SourceProfile(_Frozen):
    source: str
    file_type: Literal["csv", "xlsx"]
    encoding: str = "utf-8"
    delimiter: str = Field(default=",", min_length=1, max_length=1)
    line_ending: Literal["\n", "\r\n"] = "\n"
    quoting: Literal["minimal", "all"] = "minimal"
    tables: list[TableSpec] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_references(self) -> SourceProfile:
        known = known_concepts()
        for table in self.tables:
            for column in table.columns:
                if column.concept not in known:
                    raise ValueError(
                        f"unknown concept {column.concept!r} in table {table.name!r}; "
                        "add it to concepts.yaml first"
                    )
                if column.formatter not in FORMATTERS:
                    raise ValueError(
                        f"unknown formatter {column.formatter!r}; available: {sorted(FORMATTERS)}"
                    )
        if len({t.name for t in self.tables}) != len(self.tables):
            raise ValueError("table names must be unique")
        return self

    def table(self, name: str) -> TableSpec:
        for table in self.tables:
            if table.name == name:
                return table
        raise KeyError(f"no table {name!r} in profile {self.source!r}")


# Changes a source's layout before it is used (see ``datagen/unfamiliar.py``).
Restyle = Callable[[SourceProfile], SourceProfile]


def as_written(profile: SourceProfile) -> SourceProfile:
    """The layout the source normally writes."""
    return profile


@lru_cache(maxsize=1)
def known_concepts() -> frozenset[str]:
    return frozenset(load_concepts().ids())


@runtime_checkable
class HasSheets(Protocol):
    """A workbook exporter that can describe its sheets (needed for the column mapping key)."""

    def sheets(self, rows: list[SourceRow]) -> list[SheetInfo]: ...


class SourceExporter(Protocol):
    """What each concrete source implements."""

    profile: SourceProfile

    def project(self, firm: TruthFirm) -> list[SourceRow]: ...

    def write(self, rows: list[SourceRow], out_dir: Path) -> WriteResult: ...
