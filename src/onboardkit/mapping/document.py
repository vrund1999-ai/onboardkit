"""A mapping as a file a person reads and edits."""

from __future__ import annotations

import json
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


def write(engine: Engine, firm: str, submission_id: int, path: str) -> str:
    """The file's mapping as YAML: the standing one, or every column left out to start from."""
    with engine.connect() as connection:
        found = table.stored_file(connection, firm, submission_id, path)
        columns = table.columns(found, table.stored_rows(connection, found))
        newest = store.latest(connection, found)
    layouts = table.source_layouts(found.source)
    entries = {e["header"]: e for e in newest.columns} if newest else {}
    layout = newest.layout if newest else layouts[0] if len(layouts) == 1 else None
    lines = [f"# A {found.source} file. layout is one of: {', '.join(layouts)}"]
    lines += [f"# {name} has: {', '.join(column_map()[name])}" for name in layouts]
    lines += [
        "# Give each column of the file the column it stands for, or null to leave it out.",
        f"file: {_quoted(path)}",
        f"layout: {_quoted(layout)}",
        "columns:",
    ]
    for column in columns:
        entry = entries.get(column.header, {})
        examples = list(dict.fromkeys(column.values))[:EXAMPLES]
        note = _note("e.g. " + " | ".join(examples)) if examples else "no values"
        if entry.get("confidence") is not None:
            note += f"  [{entry['confidence']:.2f}: {_note(entry.get('reason') or '')}]"
        lines.append(f"  {_quoted(column.header)}: {_quoted(entry.get('to'))}  # {note}")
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
