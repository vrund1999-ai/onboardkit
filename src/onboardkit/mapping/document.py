"""A mapping as a file a person reads and edits."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import yaml
from sqlalchemy import Engine

from onboardkit.ingest.files import SubmissionError
from onboardkit.mapping import store, table
from onboardkit.standardize.apply import column_map

EXAMPLES = 3


def _quoted(text: str | None) -> str:
    return "null" if text is None else json.dumps(text, ensure_ascii=False)


def _note(text: str) -> str:
    return " ".join(text.split())[:100]


@dataclass(frozen=True)
class Column:
    header: str
    examples: tuple[str, ...]  # a few of the file's own values
    to: str | None  # the layout column it stands for, if any
    confidence: float | None
    reason: str | None


@dataclass(frozen=True)
class Described:
    """One file's mapping as it stands, with what is needed to change it."""

    path: str
    source: str
    state: str  # "unmapped", or the newest mapping's
    layout: str | None
    layouts: dict[str, list[str]]  # each layout the file may be, with its columns
    columns: tuple[Column, ...]


def describe(engine: Engine, firm: str, submission_id: int, path: str) -> Described:
    with engine.connect() as connection:
        found = table.stored_file(connection, firm, submission_id, path)
        columns = table.columns(found, table.stored_rows(connection, found))
        newest = store.latest(connection, found)
    layouts = table.source_layouts(found.source)
    entries = {e["header"]: e for e in newest.columns} if newest else {}
    layout = newest.layout if newest else layouts[0] if len(layouts) == 1 else None
    said = []
    for column in columns:
        entry = entries.get(column.header, {})
        examples = tuple(dict.fromkeys(column.values))[:EXAMPLES]
        said.append(
            Column(
                column.header,
                examples,
                entry.get("to"),
                entry.get("confidence"),
                entry.get("reason"),
            )
        )
    return Described(
        path,
        found.source,
        newest.status if newest else "unmapped",
        layout,
        {name: list(column_map()[name]) for name in layouts},
        tuple(said),
    )


def write(engine: Engine, firm: str, submission_id: int, path: str) -> str:
    """The file's mapping as YAML: the standing one, or every column left out to start from."""
    found = describe(engine, firm, submission_id, path)
    lines = [f"# A {found.source} file. layout is one of: {', '.join(found.layouts)}"]
    lines += [f"# {name} has: {', '.join(columns)}" for name, columns in found.layouts.items()]
    lines += [
        "# Give each column of the file the column it stands for, or null to leave it out.",
        f"file: {_quoted(path)}",
        f"layout: {_quoted(found.layout)}",
        "columns:",
    ]
    for column in found.columns:
        note = _note("e.g. " + " | ".join(column.examples)) if column.examples else "no values"
        if column.confidence is not None:
            note += f"  [{column.confidence:.2f}: {_note(column.reason or '')}]"
        lines.append(f"  {_quoted(column.header)}: {_quoted(column.to)}  # {note}")
    return "\n".join(lines) + "\n"


def read(source: Path) -> tuple[str, str, list[store.Entry]]:
    """(file, layout, entries) of a mapping file."""
    try:
        loaded = yaml.safe_load(source.read_text(encoding="utf-8-sig"))
        file, layout, columns = loaded["file"], loaded["layout"], loaded["columns"]
        entries = [store.Entry(str(k), None if v is None else str(v)) for k, v in columns.items()]
    except (OSError, UnicodeDecodeError, yaml.YAMLError, KeyError, TypeError, AttributeError):
        raise SubmissionError(
            f"{source} is not a mapping file; start from `onboardkit mapping show --file`"
        ) from None
    if not isinstance(layout, str) or not isinstance(file, str):
        raise SubmissionError(f"{source} needs a file and a layout")
    return file, layout, entries
