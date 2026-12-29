"""The intake report as one self-contained web page (E15-S3).

No scripts and nothing loaded from elsewhere. Everything that comes from a file is escaped. The
page holds no time or machine path, so one submission always gives the same page.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from html import escape

from onboardkit.lineage.rows import place
from onboardkit.report.attention import MEANINGS, Attention, Repeat
from onboardkit.report.rows import (
    CATEGORIES,
    FileAccount,
    RowReport,
    by_source,
    counts,
    row_ranges,
)
from onboardkit.report.words import (
    CATEGORY_WORDS,
    OUTCOME_WORDS,
    SOURCE_WORDS,
    reason_words,
    sentence,
)

_STYLE = """
body { font-family: system-ui, sans-serif; color: #1c1c1c; background: #fff;
       max-width: 68rem; margin: 2rem auto; padding: 0 1rem; line-height: 1.45; }
h2 { border-bottom: 1px solid #ccc; padding-bottom: .25rem; margin-top: 2.5rem; }
table { border-collapse: collapse; margin: .75rem 0; }
th, td { border: 1px solid #ccc; padding: .3rem .6rem; text-align: left; vertical-align: top; }
th { background: #f2f2f2; }
td.n { text-align: right; white-space: nowrap; }
td.rows { font-size: .85em; color: #555; overflow-wrap: anywhere; }
summary { cursor: pointer; margin: .5rem 0; }
""".strip()

_LONG = 100  # characters; a longer list of rows is folded away

# A cell is text, or a number shown to the right; ``Rows`` marks a long list of row numbers.
Cell = str | int


class Rows(str):
    """A list of row numbers, set small and folded away when long."""


def _cell(value: Cell) -> str:
    if isinstance(value, int):
        return f'<td class="n">{value:,}</td>'
    if not isinstance(value, Rows):
        return f"<td>{escape(value)}</td>"
    text = escape(value)
    if len(value) > _LONG:
        text = f"<details><summary>Show</summary>{text}</details>"
    return f'<td class="rows">{text}</td>'


def _table(headings: Sequence[str], rows: Sequence[Sequence[Cell]]) -> list[str]:
    if not rows:
        return ["<p>None.</p>"]
    head = "".join(f"<th>{escape(heading)}</th>" for heading in headings)
    body = ["<tr>" + "".join(_cell(value) for value in row) + "</tr>" for row in rows]
    return ["<table>", f"<tr>{head}</tr>", *body, "</table>"]


def _folded(title: str, content: list[str]) -> list[str]:
    return ["<details>", f"<summary>{escape(title)}</summary>", *content, "</details>"]


def _source(name: str | None) -> str:
    return SOURCE_WORDS.get(name or "", name or "Unknown source")


def _summary(report: RowReport, found: Attention) -> list[str]:
    totals = Counter(row.category for file in report.files for row in file.rows)
    loaded = sum(file.outcome == "loaded" for file in report.files)
    disagreeing = sum(not repeat.copy for repeat in found.repeats)
    by_category: list[list[Cell]] = [[CATEGORY_WORDS[c], totals[c]] for c in CATEGORIES]
    rows: list[list[Cell]] = [
        ["Files loaded", f"{loaded} of {len(report.files)}"],
        ["Rows read", sum(totals.values())],
        *by_category,
        ["Values to check", len(found.flagged)],
        ["Required facts missing", len(found.missing)],
        ["Rows that disagree with an earlier row", disagreeing],
        ["Rows that repeat an earlier row and add nothing", len(found.repeats) - disagreeing],
    ]
    return ["<h2>Summary</h2>", *_table(("What", "Count"), rows)]


def _file(file: FileAccount) -> list[str]:
    lines = [f"<h3>{escape(file.path)}</h3>"]
    if file.outcome != "loaded":
        why = OUTCOME_WORDS.get(file.outcome, sentence(file.outcome))
        detail = f" ({file.detail})" if file.detail else ""
        return [*lines, f"<p><strong>Not loaded.</strong> {escape(why + detail)}.</p>"]
    lines.append(f"<p>{escape(_source(file.source))}. {len(file.rows):,} rows read.</p>")
    table: list[list[Cell]] = [
        [
            CATEGORY_WORDS[count.category],
            reason_words(count.category, count.reason),
            len(count.rows),
            Rows(row_ranges(count.rows)),
        ]
        for count in counts(file.rows)
    ]
    return lines + _table(("What happened", "Why", "Rows", "Which rows"), table)


def _files(report: RowReport) -> list[str]:
    sources: list[list[Cell]] = [
        [_source(name), files, sum(by.values()), *[by[category] for category in CATEGORIES]]
        for name, files, by in by_source(report.files)
    ]
    headings = ("Source", "Files", "Rows read", *[CATEGORY_WORDS[c] for c in CATEGORIES])
    lines = ["<h2>Files and sources</h2>", *_table(headings, sources)]
    for file in report.files:
        lines += _file(file)
    return lines


def _repeats(repeats: Sequence[Repeat]) -> list[str]:
    return _table(
        ("Row", "Problem", "Earlier row"),
        [[r.where, reason_words("", r.reason), r.first] for r in repeats],
    )


def _attention(found: Attention) -> list[str]:
    lines = ["<h2>What needs attention</h2>"]

    lines.append("<h3>Rows that disagree with an earlier row</h3>")
    lines.append("<p>The earlier row was used; these were not.</p>")
    lines += _repeats([r for r in found.repeats if not r.copy])
    copies = [r for r in found.repeats if r.copy]
    if copies:
        lines += _folded(f"Rows that repeat an earlier row ({len(copies):,})", _repeats(copies))

    lines.append("<h3>Required facts missing</h3>")
    lacking = Counter((m.entity, m.fact) for m in found.missing)
    lines += _table(
        ("What", "Missing", "How many"),
        [
            [sentence(entity), fact.replace("_", " "), n]
            for (entity, fact), n in sorted(lacking.items())
        ],
    )
    if found.missing:
        each: list[list[Cell]] = [
            [sentence(m.thing), m.fact.replace("_", " "), m.where or ""] for m in found.missing
        ]
        lines += _folded("Each one", _table(("Which", "Missing", "Built from"), each))

    lines.append("<h3>Values to check</h3>")
    lines += _table(
        ("Why", "Values"),
        [[sentence(MEANINGS.get(flag, flag)), n] for flag, n in found.flag_counts],
    )
    if found.flagged:
        values: list[list[Cell]] = [
            [
                place(v.file, v.sheet, v.row_number),
                v.column,
                v.original,
                "; ".join(sentence(MEANINGS.get(flag, flag)) for flag in v.flags),
            ]
            for v in found.flagged
        ]
        title = f"Each value ({len(values):,})"
        lines += _folded(title, _table(("Row", "Column", "As written", "Why"), values))

    lines.append("<h3>Values rewritten in a standard form</h3>")
    lines += _table(
        ("File", "Column", "Values"), [[c.file, c.column, c.count] for c in found.changed]
    )
    return lines


def render(report: RowReport, found: Attention) -> str:
    """The whole report as an HTML document."""
    title = escape(f"Intake report: {report.firm}")
    lines = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" '
        "content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{title}</title>",
        f"<style>\n{_STYLE}\n</style>",
        "</head>",
        "<body>",
        f"<h1>{title}</h1>",
        f"<p>Submission {report.submission_id}.</p>",
        *_summary(report, found),
        *_files(report),
        *_attention(found),
        "</body>",
        "</html>",
    ]
    return "\n".join(lines) + "\n"
