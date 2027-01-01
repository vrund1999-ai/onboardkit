"""The ``onboardkit`` command line. It only parses arguments and prints; logic lives in packages."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from sqlalchemy import Engine
from sqlalchemy.exc import ArgumentError, OperationalError

from onboardkit.api.app import create_app
from onboardkit.assist.client import check as check_service
from onboardkit.assist.errors import ServiceError
from onboardkit.assist.record import MissingRecordingError
from onboardkit.assist.record import check as check_as_a_step
from onboardkit.db import migrate
from onboardkit.db.engine import make_engine
from onboardkit.db.settings import DATABASE_URL_VARIABLE, database_url, safe_url
from onboardkit.evaluate.check import RowsAndLineage, check_rows_and_lineage
from onboardkit.evaluate.exceptions import ExceptionScores, score_exceptions
from onboardkit.evaluate.matches import MatchScores, at_or_above, score_matches
from onboardkit.evaluate.values import OUTCOMES, Values, score_values
from onboardkit.ingest.files import SubmissionError
from onboardkit.ingest.read import FALLBACK_ENCODING
from onboardkit.ingest.submit import (
    Submission,
    find_firm,
    list_firms,
    list_submissions,
    show_submission,
    submit,
)
from onboardkit.lineage.rows import RowTrace, place, trace_row
from onboardkit.lineage.values import KINDS, Trace, trace_value
from onboardkit.mapping import store as mapping_store
from onboardkit.mapping.document import read as read_mapping
from onboardkit.mapping.document import write as write_mapping
from onboardkit.mapping.suggest import suggest_submission
from onboardkit.matching.decide import (
    APPROVED,
    REJECTED,
    decide,
    decide_by_hand,
    decisions,
    undo,
    undo_by_hand,
    waiting,
)
from onboardkit.matching.judge import DEFAULT_LIMIT, judge
from onboardkit.matching.store import Listed, Stored, listed, run_match
from onboardkit.model.log import history
from onboardkit.model.tables import MATCH_KINDS, ROW_ROLES, VERDICTS
from onboardkit.model.thresholds import Thresholds, change, shown
from onboardkit.reconcile.find import MISSING, STALE, Finding
from onboardkit.reconcile.health import measure_current, trend
from onboardkit.reconcile.rules import change as change_order
from onboardkit.reconcile.rules import shown as shown_order
from onboardkit.reconcile.work import (
    ACCEPTED,
    ASSIGNED,
    FIXED,
    NOTED,
    REOPENED,
    Item,
    record,
    worklist,
)
from onboardkit.reconcile.work import history as exception_history
from onboardkit.report.attention import MEANINGS, Attention, report_attention
from onboardkit.report.page import render
from onboardkit.report.rows import RowReport, by_source, counts, report_rows, row_ranges
from onboardkit.review.behind import decisions_behind
from onboardkit.review.conflicts import confirm, conflicts
from onboardkit.review.evidence import show
from onboardkit.review.patterns import decide_all, patterns, select
from onboardkit.review.progress import progress
from onboardkit.review.queue import DEFAULT_LIMIT as QUEUE_LIMIT
from onboardkit.review.queue import review_queue
from onboardkit.review.split import split
from onboardkit.screen.run import run as run_screen
from onboardkit.standardize.apply import Outcome, rebuild, standardize
from onboardkit.standardize.contact import Address
from onboardkit.standardize.names import Name
from onboardkit.workbook.changes import changes as what_changed
from onboardkit.workbook.changes import write as write_changes
from onboardkit.workbook.content import summarize
from onboardkit.workbook.exceptions import view as exceptions_view
from onboardkit.workbook.exceptions import write as write_exceptions
from onboardkit.workbook.write import write as write_workbook

EXIT_ERROR = 1
EXIT_INCOMPLETE = 3  # stored, but some file was not loaded (2 is Typer's usage error)

app = typer.Typer(no_args_is_help=True, help="Onboard an advisor firm's exports.")
db_app = typer.Typer(no_args_is_help=True, help="Manage the database schema.")
app.add_typer(db_app, name="db")
submissions_app = typer.Typer(no_args_is_help=True, help="Look at what a firm submitted.")
app.add_typer(submissions_app, name="submissions")
firms_app = typer.Typer(no_args_is_help=True, help="Look at the firms in the database.")
app.add_typer(firms_app, name="firms")
trace_app = typer.Typer(no_args_is_help=True, help="Ask where the model's values came from.")
app.add_typer(trace_app, name="trace")

mapping_app = typer.Typer(
    no_args_is_help=True, help="Say what the columns of an unfamiliar file mean."
)
app.add_typer(mapping_app, name="mapping")

ai_app = typer.Typer(no_args_is_help=True, help="The AI service.")
app.add_typer(ai_app, name="ai")

merge_app = typer.Typer(no_args_is_help=True, help="Say which matches are right.")
app.add_typer(merge_app, name="merge")

settings_app = typer.Typer(no_args_is_help=True, help="What a firm lets happen without a person.")
app.add_typer(settings_app, name="settings")

review_app = typer.Typer(no_args_is_help=True, help="Work through what waits for a person.")
app.add_typer(review_app, name="review")

reconcile_app = typer.Typer(no_args_is_help=True, help="Where a firm's sources disagree.")
app.add_typer(reconcile_app, name="reconcile")

Firm = Annotated[str, typer.Option("--firm", help="The firm the files belong to.")]

workbook_app = typer.Typer(no_args_is_help=True, help="The client-ready Excel workbook.")
app.add_typer(workbook_app, name="workbook")


def _with_database(action: Callable[[str], None]) -> None:
    """Run ``action`` with the configured URL, reporting problems without ever showing secrets."""
    url = database_url()
    try:
        shown = safe_url(url)
    except ArgumentError:
        typer.echo(f"error: {DATABASE_URL_VARIABLE} is not a valid database URL", err=True)
        raise typer.Exit(1) from None
    try:
        action(url)
    except migrate.MigrationStoppedError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(EXIT_ERROR) from None
    except OperationalError as error:
        reason = str(error.orig).splitlines()[0]
        typer.echo(f"error: cannot use the database {shown}: {reason}", err=True)
        raise typer.Exit(1) from None


@db_app.command()
def upgrade() -> None:
    """Bring the database to the latest schema version."""

    def run(url: str) -> None:
        migrate.upgrade(url)
        typer.echo(f"database is at {migrate.current_revision(url)}")

    _with_database(run)


@db_app.command()
def current() -> None:
    """Print the schema version the database is at."""

    def run(url: str) -> None:
        typer.echo(migrate.current_revision(url) or "no migrations applied")

    _with_database(run)


def _with_schema(action: Callable[[Engine], None]) -> None:
    """Run ``action`` against a database that is known to be up to date."""

    def run(url: str) -> None:
        if migrate.current_revision(url) != migrate.head_revision():
            typer.echo(
                "error: the database is not up to date; run `onboardkit db upgrade`", err=True
            )
            raise typer.Exit(EXIT_ERROR)
        engine = make_engine(url)
        try:
            action(engine)
        except SubmissionError as error:
            typer.echo(f"error: {error}", err=True)
            raise typer.Exit(EXIT_ERROR) from None
        finally:
            engine.dispose()

    _with_database(run)


def _print(submission: Submission) -> None:
    width = max((len(f.path) for f in submission.files), default=0)
    for f in submission.files:
        line = f"  {f.path:{width}}  {f.source or '-':16}  {f.outcome:12}  {f.rows:>6} rows"
        typer.echo(f"{line}  {f.detail}".rstrip())
        if f.encoding == FALLBACK_ENCODING:
            typer.echo("      read as Windows-1252 (not valid UTF-8): check accented characters")
        if f.roles:
            counted = ", ".join(f"{role} {f.roles[role]}" for role in ROW_ROLES if role in f.roles)
            typer.echo(f"      {counted}")
        elif f.outcome == "loaded":
            typer.echo("      rows not classified: no recognized layout")
    loaded = sum(f.outcome == "loaded" for f in submission.files)
    rows = sum(f.rows for f in submission.files)
    typer.echo(f"{len(submission.files)} files, {loaded} loaded, {rows} rows")


def _sources(stated: list[str]) -> dict[str, str]:
    sources = {}
    for item in stated:
        path, separator, kind = item.rpartition("=")
        if not separator or not path:
            raise SubmissionError(f"--source takes PATH=KIND, not {item!r}")
        sources[path.replace("\\", "/")] = kind
    return sources


@app.command()
def ingest(
    folder: Annotated[Path, typer.Argument(help="A folder of a firm's exports.")],
    firm: Firm,
    source: Annotated[
        list[str] | None,
        typer.Option(help="State a file's source: PATH=custodian|crm|book_of_business."),
    ] = None,
) -> None:
    """Submit a folder of exports and load every file as it is."""

    def run(engine: Engine) -> None:
        submission, new = submit(engine, folder, firm, _sources(source or []))
        if submission.new_firm:
            typer.echo(f"new firm: {submission.firm}")
        if new:
            typer.echo(f"submission {submission.id} for {submission.firm}")
        else:
            typer.echo(
                f"submission {submission.id} already exists for {submission.firm}; "
                "nothing was changed"
            )
        _print(submission)
        if not submission.complete:
            raise typer.Exit(EXIT_INCOMPLETE)

    _with_schema(run)


def _print_report(outcome: Outcome, show_flags: bool) -> None:
    reports = outcome.files
    width = max((len(r.path) for r in reports), default=0)
    for r in reports:
        if r.skipped:
            typer.echo(f"  {r.path:{width}}  not standardized: {r.skipped}")
            continue
        typer.echo(
            f"  {r.path:{width}}  {r.rows:>6} rows  {r.values:>7} values  "
            f"{r.changed:>6} changed  {len(r.flagged):>5} flagged"
        )
        counts = Counter(flag for value in r.flagged for flag in value.flags)
        if counts:
            typer.echo("      " + ", ".join(f"{flag} {n}" for flag, n in sorted(counts.items())))
        if show_flags:
            for f in r.flagged:
                sheet = f" [{f.sheet}]" if f.sheet else ""
                typer.echo(
                    f"      {r.path}{sheet} row {f.row_number}, {f.column}: "
                    f"{f.original!r} ({', '.join(f.flags)})"
                )
    model = outcome.model
    typer.echo("model: " + ", ".join(f"{n} {name}" for name, n in model.counts.items()))
    for reason, n in sorted(Counter(u.reason for u in model.unused).items()):
        typer.echo(f"      {n} rows not fully used: {reason}")
    if show_flags:
        for u in model.unused:
            sheet = f" [{u.sheet}]" if u.sheet else ""
            typer.echo(f"      {u.path}{sheet} row {u.row_number}: {u.reason}")


@app.command(name="standardize")
def standardize_command(
    submission_id: int,
    firm: Firm,
    as_of: Annotated[
        datetime | None,
        typer.Option(formats=["%Y-%m-%d"], help="Report date for files that state none."),
    ] = None,
    show_flags: Annotated[bool, typer.Option(help="List every flagged value.")] = False,
) -> None:
    """Clean a submission's values and rebuild the firm's model from them."""

    def run(engine: Engine) -> None:
        outcome = standardize(engine, firm, submission_id, as_of.date() if as_of else None)
        typer.echo(f"submission {submission_id} standardized")
        _print_report(outcome, show_flags)
        if any(r.skipped for r in outcome.files):
            raise typer.Exit(EXIT_INCOMPLETE)

    _with_schema(run)


@ai_app.command("check")
def ai_check_command(
    firm: Annotated[
        str | None,
        typer.Option(help="Ask as a step does for this firm: by ONBOARDKIT_AI, and kept."),
    ] = None,
) -> None:
    """Ask the AI service one tiny question, which is billed, to see that it can be used."""
    if firm is not None:

        def run(engine: Engine) -> None:
            try:
                said = check_as_a_step(engine, firm)
            except (MissingRecordingError, ServiceError) as error:
                typer.echo(f"error: {error}", err=True)
                raise typer.Exit(EXIT_ERROR) from None
            if said.answer is None:
                typer.echo(f"no suggestion was made: {said.why_not}")
            else:
                typer.echo(f"a suggestion was made (ready: {str(said.answer.ready).lower()})")

        _with_schema(run)
        return
    try:
        model = check_service()
    except ServiceError as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(EXIT_ERROR) from None
    typer.echo(f"the AI service can be used (model {model})")


Who = Annotated[
    str | None,
    typer.Option(
        "--by",
        envvar="ONBOARDKIT_REVIEWER",
        help="Who is deciding. Default: the account you are signed in as.",
    ),
]
Why = Annotated[str | None, typer.Option("--why", help="Why, for the record.")]
SubmissionArgument = Annotated[int, typer.Argument(metavar="SUBMISSION")]
MappedFile = Annotated[str, typer.Option("--file", help="A file of the submission.")]


@mapping_app.command("show")
def mapping_show_command(
    submission_id: SubmissionArgument,
    firm: Firm,
    file: Annotated[str | None, typer.Option(help="Print this file's mapping, to edit.")] = None,
) -> None:
    """List the files no layout matched, or print one file's mapping with example values."""

    def run(engine: Engine) -> None:
        if file is not None:
            typer.echo(write_mapping(engine, firm, submission_id, file), nl=False)
            return
        found = mapping_store.overview(engine, firm, submission_id)
        if not found:
            typer.echo("every file of this submission matched a known layout")
        for each in found:
            line = f"  {each.path}  {each.source or '-'}  {each.state}  {each.layout or ''}"
            typer.echo(line.rstrip())

    _with_schema(run)


@mapping_app.command("suggest")
def mapping_suggest_command(submission_id: SubmissionArgument, firm: Firm) -> None:
    """Offer a confirmed mapping for each unmapped file, or else ask the AI service."""

    def run(engine: Engine) -> None:
        try:
            asked = suggest_submission(engine, firm, submission_id)
        except (MissingRecordingError, ServiceError) as error:
            typer.echo(f"error: {error}", err=True)
            raise typer.Exit(EXIT_ERROR) from None
        if not asked:
            typer.echo("no file is waiting for a suggestion")
        for each in asked:
            typer.echo(f"  {each.path}  {each.note}")
        if any(each.proposed for each in asked):
            typer.echo(
                "a proposal that is not approved changes nothing; "
                "see each with `onboardkit mapping show --file`"
            )

    _with_schema(run)


@mapping_app.command("set")
def mapping_set_command(
    submission_id: SubmissionArgument,
    mapping_file: Annotated[Path, typer.Argument(help="Written from `mapping show --file`.")],
    firm: Firm,
    who: Who = None,
    why: Why = None,
) -> None:
    """Propose a mapping written by hand. Nothing changes until it is approved."""

    def run(engine: Engine) -> None:
        path, layout, entries = read_mapping(mapping_file)
        mapping_store.propose(engine, firm, submission_id, path, layout, entries, who=who, why=why)
        carried = sum(e.to is not None for e in entries)
        typer.echo(
            f"proposed for {path}: {layout}, {carried} of {len(entries)} columns carried over; "
            "waiting for `onboardkit mapping approve`"
        )

    _with_schema(run)


@mapping_app.command("approve")
def mapping_approve_command(
    submission_id: SubmissionArgument,
    file: MappedFile,
    firm: Firm,
    who: Who = None,
    why: Why = None,
) -> None:
    """Apply the mapping of a file that is waiting."""

    def run(engine: Engine) -> None:
        roles = mapping_store.approve(engine, firm, submission_id, file, who=who, why=why)
        counted = ", ".join(f"{role} {roles[role]}" for role in ROW_ROLES if role in roles)
        typer.echo(f"approved for {file}: {counted}")
        typer.echo(f"run `onboardkit standardize {submission_id}` to build the model with it")

    _with_schema(run)


@mapping_app.command("withdraw")
def mapping_withdraw_command(
    submission_id: SubmissionArgument,
    file: MappedFile,
    firm: Firm,
    who: Who = None,
    why: Why = None,
) -> None:
    """Take back an approved mapping: the file waits for one again."""

    def run(engine: Engine) -> None:
        rebuilt = mapping_store.withdraw(engine, firm, submission_id, file, who, why)
        typer.echo(f"withdrew the mapping of {file}; its rows are no longer used")
        if rebuilt:
            typer.echo("the model was built again without it")
        typer.echo(f"run `onboardkit match {submission_id}` to compare the rows that are left")

    _with_schema(run)


@mapping_app.command("reject")
def mapping_reject_command(
    submission_id: SubmissionArgument,
    file: MappedFile,
    firm: Firm,
    who: Who = None,
    why: Why = None,
) -> None:
    """Turn down the mapping of a file that is waiting."""

    def run(engine: Engine) -> None:
        mapping_store.reject(engine, firm, submission_id, file, who=who, why=why)
        typer.echo(f"rejected the mapping of {file}")

    _with_schema(run)


def _print_stored(stored: Stored) -> None:
    typer.echo(f"submission {stored.submission_id} matched: {stored.mentions} mentions compared")
    for kind in MATCH_KINDS:
        counted = ", ".join(f"{stored.verdicts[kind, v]} {v}" for v in VERDICTS)
        typer.echo(f"  {kind}: {counted}; {stored.groups[kind]} groups")


@app.command(name="match")
def match_command(submission_id: int, firm: Firm) -> None:
    """Find which rows of a standardized submission speak of the same person or household."""

    def run(engine: Engine) -> None:
        _print_stored(run_match(engine, firm, submission_id))

    _with_schema(run)


def _print_candidates(found: Listed) -> None:
    typer.echo(f"submission {found.submission_id} for {found.firm}: {len(found.pairs)} candidates")
    verdict = ""
    for pair in found.pairs:
        if pair.verdict != verdict:
            verdict = pair.verdict
            typer.echo(verdict)
        kept_apart = verdict == "match" and not pair.same_group
        note = "  (not grouped: another record of one conflicts)" if kept_apart else ""
        how = pair.decision or ("applied by threshold" if pair.by_threshold else "")
        tag = f"  [{how}]" if how else ""
        typer.echo(f"  #{pair.number} {pair.kind} {pair.confidence:.2f} {pair.rule}{note}{tag}")
        for side in (pair.left, pair.right):
            typer.echo(f"      {side.where}, {side.slot}: {side.name}")
        for label, supports in (("for", True), ("against", False)):
            said = [f"{e.fact} {e.finding}" for e in pair.evidence if e.supports is supports]
            if said:
                typer.echo(f"      {label}: {', '.join(said)}")
        if pair.note:
            typer.echo(f"      service says {pair.note}")


@app.command(name="judge")
def judge_command(
    firm: Firm,
    submission: Annotated[int | None, typer.Option(help="Default: the latest matched.")] = None,
    limit: Annotated[
        int, typer.Option(min=1, help="At most this many pairs; each is a billed request.")
    ] = DEFAULT_LIMIT,
) -> None:
    """Ask the AI service about uncertain pairs; off unless ONBOARDKIT_AI says otherwise."""

    def run(engine: Engine) -> None:
        try:
            done = judge(engine, firm, submission, limit)
        except (MissingRecordingError, ServiceError) as error:
            typer.echo(f"error: {error}", err=True)
            raise typer.Exit(EXIT_ERROR) from None
        typer.echo(
            f"{done.uncertain} uncertain pairs without an answer, {done.suggested} suggested"
        )
        if done.why_not:
            typer.echo(f"stopped: {done.why_not}")
        if done.suggested:
            typer.echo("no verdict changed; read them with `onboardkit matches`")

    _with_schema(run)


@app.command(name="matches")
def matches_command(
    firm: Firm,
    submission: Annotated[int | None, typer.Option(help="Default: the latest matched.")] = None,
    verdict: Annotated[str | None, typer.Option(help=" | ".join(VERDICTS))] = None,
    kind: Annotated[str | None, typer.Option(help=" | ".join(MATCH_KINDS))] = None,
) -> None:
    """List the matching candidates by verdict, with their evidence and where each row is."""

    def run(engine: Engine) -> None:
        _print_candidates(listed(engine, firm, submission, verdict, kind))

    _with_schema(run)


SubmissionOption = Annotated[int | None, typer.Option(help="Default: the latest matched.")]
Numbers = Annotated[list[int], typer.Argument(help="Candidate numbers, as `matches` shows them.")]
Mentioned = Annotated[str, typer.Argument(help="A mention as file:row:slot.")]
APPLY_NEXT = "`onboardkit merge apply` puts decisions into the model"


@merge_app.command("waiting")
def merge_waiting_command(
    firm: Firm,
    submission: SubmissionOption = None,
    kind: Annotated[str | None, typer.Option(help=" | ".join(MATCH_KINDS))] = None,
) -> None:
    """List the matches and uncertain pairs nobody has decided on."""

    def run(engine: Engine) -> None:
        _print_candidates(waiting(engine, firm, submission, kind))

    _with_schema(run)


def _decide(firm: str, numbers: list[int], decision: str, who: str | None, why: str | None) -> None:
    def run(engine: Engine) -> None:
        count = decide(engine, firm, numbers, decision, who, why)
        noun = "candidate" if count == 1 else "candidates"
        typer.echo(f"{decision} {count} {noun}; {APPLY_NEXT}")

    _with_schema(run)


@merge_app.command("approve")
def merge_approve_command(numbers: Numbers, firm: Firm, who: Who = None, why: Why = None) -> None:
    """Say that the two sides of each candidate are the same."""
    _decide(firm, numbers, APPROVED, who, why)


@merge_app.command("reject")
def merge_reject_command(numbers: Numbers, firm: Firm, who: Who = None, why: Why = None) -> None:
    """Say that the two sides of each candidate are different."""
    _decide(firm, numbers, REJECTED, who, why)


def _by_hand(
    firm: str,
    left: str,
    right: str,
    submission: int | None,
    decision: str,
    who: str | None,
    why: str | None,
) -> None:
    def run(engine: Engine) -> None:
        decide_by_hand(engine, firm, left, right, decision, submission, who, why)
        typer.echo(f"{decision} {left} and {right}; {APPLY_NEXT}")

    _with_schema(run)


@merge_app.command("same")
def merge_same_command(
    left: Mentioned,
    right: Mentioned,
    firm: Firm,
    submission: SubmissionOption = None,
    who: Who = None,
    why: Why = None,
) -> None:
    """Say that two mentions are the same, whether or not matching paired them."""
    _by_hand(firm, left, right, submission, APPROVED, who, why)


@merge_app.command("different")
def merge_different_command(
    left: Mentioned,
    right: Mentioned,
    firm: Firm,
    submission: SubmissionOption = None,
    who: Who = None,
    why: Why = None,
) -> None:
    """Say that two mentions are different."""
    _by_hand(firm, left, right, submission, REJECTED, who, why)


@merge_app.command("undo")
def merge_undo_command(numbers: Numbers, firm: Firm, who: Who = None, why: Why = None) -> None:
    """Take back the decision on each candidate; it waits again."""

    def run(engine: Engine) -> None:
        count = undo(engine, firm, numbers, who, why)
        noun = "decision" if count == 1 else "decisions"
        typer.echo(f"withdrew {count} {noun}; {APPLY_NEXT}")

    _with_schema(run)


@merge_app.command("undo-pair")
def merge_undo_pair_command(
    left: Mentioned,
    right: Mentioned,
    firm: Firm,
    submission: SubmissionOption = None,
    who: Who = None,
    why: Why = None,
) -> None:
    """Take back a decision on two mentions, named as `merge decisions` names them."""

    def run(engine: Engine) -> None:
        undo_by_hand(engine, firm, left, right, submission, who, why)
        typer.echo(f"withdrew the decision on {left} and {right}; {APPLY_NEXT}")

    _with_schema(run)


@merge_app.command("apply")
def merge_apply_command(
    firm: Firm,
    submission: Annotated[int | None, typer.Option(help="Default: the one in the model.")] = None,
) -> None:
    """Build the model again with the decisions: approved matches merged, rejected ones apart."""

    def run(engine: Engine) -> None:
        number, model = rebuild(engine, firm, submission)
        done = model.applied
        typer.echo(f"submission {number}: model rebuilt")
        typer.echo(
            f"  {done.contacts_combined} contacts combined into another, "
            f"{done.owners_added} account owners added"
        )
        if done.by_threshold:
            typer.echo(f"  {len(done.by_threshold)} pairs applied by threshold")
        if done.left:
            typer.echo(
                f"  {done.left} approved pairs not applied: households, people with no CRM "
                "contact, or kept apart by a rejection"
            )
        counts = model.counts
        typer.echo(f"  model: {counts['clients']} clients, {counts['owners']} owners")

    _with_schema(run)


@merge_app.command("decisions")
def merge_decisions_command(firm: Firm, submission: SubmissionOption = None) -> None:
    """List what has been decided."""

    def run(engine: Engine) -> None:
        found = decisions(engine, firm, submission)
        noun = "decision" if len(found) == 1 else "decisions"
        typer.echo(f"{len(found)} {noun}")
        for decision in found:
            typer.echo(f"  {decision.decision} {decision.kind}")
            typer.echo(f"      {decision.left}")
            typer.echo(f"      {decision.right}")

    _with_schema(run)


def _print_thresholds(thresholds: Thresholds) -> None:
    for name, value in (("mapping", thresholds.mapping), ("merge", thresholds.merge)):
        said = "off: nothing without a person" if value is None else f"{value} or above"
        typer.echo(f"{name}: {said}")


@settings_app.command("show")
def settings_show_command(firm: Firm) -> None:
    """Show the firm's thresholds."""

    def run(engine: Engine) -> None:
        _print_thresholds(shown(engine, firm))

    _with_schema(run)


Threshold = Annotated[str | None, typer.Option(help="From 0 to 1, or off.")]


@settings_app.command("set")
def settings_set_command(
    firm: Firm,
    mapping: Threshold = None,
    merge: Threshold = None,
    who: Who = None,
    why: Why = None,
) -> None:
    """Set how sure a suggestion must be to be applied without a person."""

    def run(engine: Engine) -> None:
        _print_thresholds(change(engine, firm, mapping, merge, who, why))
        typer.echo("merges follow at the next `onboardkit merge apply`")

    _with_schema(run)


@review_app.command("list")
def review_list_command(
    firm: Firm,
    limit: Annotated[int, typer.Option(min=1, help="How many pairs to show.")] = QUEUE_LIMIT,
) -> None:
    """List what waits for a person, what matters most first."""

    def run(engine: Engine) -> None:
        queue = review_queue(engine, firm, limit)
        if flagged := conflicts(engine, firm):
            typer.echo(f"{_disagreements(len(flagged))}; see `onboardkit review conflicts`")
        if not (queue.files or queue.total_pairs):
            typer.echo("nothing is waiting")
            return
        if queue.files:
            typer.echo(f"{len(queue.files)} files waiting for a mapping")
            for file in queue.files:
                typer.echo(
                    f"  {file.path}  {file.state}, {file.rows} rows, "
                    f"submission {file.submission_id}"
                )
        if queue.total_pairs:
            typer.echo(f"{queue.total_pairs} person pairs waiting; the first {len(queue.pairs)}")
            for item in queue.pairs:
                pair = item.pair
                typer.echo(
                    f"  #{pair.number}  {item.at_stake:,.2f} at stake  "
                    f"{pair.verdict} {pair.confidence:.2f}"
                )
                for side in (pair.left, pair.right):
                    typer.echo(f"      {side.where}, {side.slot}: {side.name}")

    _with_schema(run)


@review_app.command("show")
def review_show_command(
    number: Annotated[int, typer.Argument(help="A pair's number, as `review list` shows it.")],
    firm: Firm,
) -> None:
    """Show both records of a pair side by side, and everything known about them."""

    def run(engine: Engine) -> None:
        found = show(engine, firm, number)
        pair = found.pair
        typer.echo(f"#{pair.number}  {pair.kind}  {pair.verdict} {pair.confidence:.2f} {pair.rule}")
        for label, supports in (("for", True), ("against", False)):
            said = [f"{e.fact} {e.finding}" for e in pair.evidence if e.supports is supports]
            if said:
                typer.echo(f"  {label}: {', '.join(said)}")
        if pair.note:
            typer.echo(f"  the AI service says {pair.note}")
        for side in found.sides:
            typer.echo(f"\n{side.name}")
            for row in side.rows:
                typer.echo(f"  {row.where}")
                width = max((len(header) for header, _ in row.values), default=0)
                for header, value in row.values:
                    mark = "  (from a row above)" if header in row.filled else ""
                    typer.echo(f"    {header:{width}}  {value}{mark}")
        if found.earlier:
            typer.echo("\ndecided before")
            for entry in found.earlier:
                why = f": {entry.why}" if entry.why else ""
                typer.echo(f"  {entry.at:%Y-%m-%d %H:%M}  {entry.who}  {entry.action}{why}")

    _with_schema(run)


@review_app.command("patterns")
def review_patterns_command(firm: Firm, submission: SubmissionOption = None) -> None:
    """The reasons person pairs are waiting, and how many wait for each."""

    def run(engine: Engine) -> None:
        for p in patterns(engine, firm, submission):
            typer.echo(f"  {p.rule:26} {p.verdict:9} {p.confidence:.2f}  {p.pairs} pairs")

    _with_schema(run)


Rule = Annotated[str, typer.Option(help="A rule, as `review patterns` names it.")]
Yes = Annotated[bool, typer.Option("--yes", help="Decide them; without it, only show them.")]


def _bulk(
    decision: str,
    verb: str,
    firm: str,
    rule: str,
    yes: bool,
    submission: int | None,
    who: str | None,
    why: str | None,
) -> None:
    def run(engine: Engine) -> None:
        found = select(engine, firm, rule, decision, submission)
        for pair in found.chosen:
            typer.echo(f"  #{pair.number}  {pair.left.where}  =  {pair.right.where}")
        if found.held:
            numbers = ", ".join(f"#{p.number}" for p in found.held)
            typer.echo(f"left for one at a time, another record conflicts: {numbers}")
        if not yes:
            typer.echo(f"would {verb} {len(found.chosen)} pairs; nothing was decided (--yes does)")
            return
        count = decide_all(engine, firm, found, decision, who, why)
        typer.echo(f"{decision} {count} pairs; {APPLY_NEXT}")

    _with_schema(run)


@review_app.command("approve-all")
def review_approve_all_command(
    rule: Rule,
    firm: Firm,
    yes: Yes = False,
    submission: SubmissionOption = None,
    who: Who = None,
    why: Why = None,
) -> None:
    """Approve every waiting person pair that one rule made."""
    _bulk(APPROVED, "approve", firm, rule, yes, submission, who, why)


@review_app.command("reject-all")
def review_reject_all_command(
    rule: Rule,
    firm: Firm,
    yes: Yes = False,
    submission: SubmissionOption = None,
    who: Who = None,
    why: Why = None,
) -> None:
    """Reject every waiting person pair that one rule made."""
    _bulk(REJECTED, "reject", firm, rule, yes, submission, who, why)


@review_app.command("split")
def review_split_command(
    mention: Annotated[str, typer.Argument(help="A record, as `merge decisions` names it.")],
    firm: Firm,
    submission: SubmissionOption = None,
    who: Who = None,
    why: Why = None,
) -> None:
    """Keep one record apart from everything it is grouped with."""

    def run(engine: Engine) -> None:
        found = split(engine, firm, mention, submission, who, why)
        for other in found.apart_from:
            typer.echo(f"  kept apart from {other}")
        for left, right in found.joined:
            typer.echo(f"  approved, to keep them together: {left} = {right}")
        typer.echo(APPLY_NEXT)

    _with_schema(run)


def _disagreements(count: int) -> str:
    noun = "disagreement waits" if count == 1 else "disagreements wait"
    return f"{count} {noun} for a lead"


@review_app.command("conflicts")
def review_conflicts_command(firm: Firm) -> None:
    """Where one reviewer's decision differs from another's, until a lead confirms."""

    def run(engine: Engine) -> None:
        found = conflicts(engine, firm)
        typer.echo(_disagreements(len(found)))
        for conflict in found:
            typer.echo(f"  #{conflict.latest.number}  {conflict.latest.subject}")
            for label, entry in (("was", conflict.earlier), ("now", conflict.latest)):
                why = f": {entry.why}" if entry.why else ""
                typer.echo(f"      {label}: {entry.who}, {entry.action}{why}")

    _with_schema(run)


@review_app.command("confirm")
def review_confirm_command(
    number: Annotated[int, typer.Argument(help="As `review conflicts` shows it.")],
    firm: Firm,
    who: Who = None,
    why: Why = None,
) -> None:
    """Confirm that the latest decision stands, and clear the flag."""

    def run(engine: Engine) -> None:
        found = confirm(engine, firm, number, who, why)
        typer.echo(f"confirmed: {found.latest.action} by {found.latest.who} stands")

    _with_schema(run)


@app.command(name="serve")
def serve_command(
    port: Annotated[int, typer.Option(help="The port on this machine.")] = 8000,
) -> None:
    """Serve the review API to this machine only; its pages are described at /docs."""

    def run(engine: Engine) -> None:
        uvicorn.run(create_app(engine), host="127.0.0.1", port=port)

    _with_schema(run)


@review_app.command("progress")
def review_progress_command(firm: Firm) -> None:
    """What is resolved, what remains and what blocks completion."""

    def run(engine: Engine) -> None:
        found = progress(engine, firm)
        typer.echo(
            f"submission {found.submission_id}: {found.resolved} person pairs resolved "
            f"({found.approved} approved, {found.rejected} rejected, "
            f"{found.by_threshold} by threshold), {found.waiting} waiting"
        )
        if not found.blockers:
            typer.echo("the review is complete")
            return
        typer.echo("not complete:")
        for blocker in found.blockers:
            typer.echo(f"  {blocker}")

    _with_schema(run)


@app.command(name="screen")
def screen_command(
    port: Annotated[int, typer.Option(help="The screen's port on this machine.")] = 8501,
) -> None:
    """Open the review screen, for this machine only, at http://127.0.0.1:PORT."""

    def run(engine: Engine) -> None:
        typer.echo(f"the review screen is at http://127.0.0.1:{port} (Ctrl+C stops it)")
        raise typer.Exit(run_screen(engine, port))

    _with_schema(run)


@app.command(name="history")
def history_command(
    firm: Firm,
    about: Annotated[
        str | None, typer.Option(help="Only entries naming this: a file, a mention.")
    ] = None,
) -> None:
    """Show who decided what, when and why, oldest first."""

    def run(engine: Engine) -> None:
        found = history(engine, firm, about)
        typer.echo(f"{len(found)} {'entry' if len(found) == 1 else 'entries'}")
        for entry in found:
            typer.echo(f"  {entry.at:%Y-%m-%d %H:%M}  {entry.who}  {entry.action}")
            typer.echo(f"      {entry.subject}")
            if entry.was:
                typer.echo(f"      was: {entry.was}")
            if entry.why:
                typer.echo(f"      why: {entry.why}")

    _with_schema(run)


def _print_match_scores(scores: MatchScores) -> None:
    typer.echo(f"submission {scores.submission_id} for {scores.firm}, against the answer key")
    for kind, counted in scores.kinds.items():
        typer.echo(f"{kind}: pairs of rows by difficulty")
        for level, of in counted.levels.items():
            typer.echo(
                f"  {level:8}  {of.expected:>6} expected  {of.found:>6} found  "
                f"{of.missed:>6} missed  {of.wrong:>4} wrongly matched"
            )
            if of.initial or of.nameless:
                typer.echo(
                    f"            of those missed: {of.initial} with a first name as an initial, "
                    f"{of.nameless} with a row whose name cannot be read"
                )
        if counted.unjudged:
            typer.echo(
                f"  {counted.unjudged} grouped pairs not judged: a name of the book fits nobody"
            )
        for line in counted.wrong_pairs:
            typer.echo(f"  wrong: {line}")
        if kind == "person":
            typer.echo("  a merge threshold of each value would let through:")
            for confidence, made in at_or_above(counted.by_confidence).items():
                unjudged = f", {made.unjudged} not judged" if made.unjudged else ""
                typer.echo(
                    f"    {confidence}  {made.pairs:>6} matches  {made.wrong:>4} wrong{unjudged}"
                )


@app.command(name="score-matches")
def score_matches_command(
    dataset: Annotated[
        Path, typer.Argument(help="The generated dataset whose exports/ was submitted.")
    ],
    firm: Firm,
    submission: Annotated[int | None, typer.Option(help="Default: the latest matched.")] = None,
) -> None:
    """Count the expected pairs that matching found, missed and wrongly matched."""

    def run(engine: Engine) -> None:
        _print_match_scores(score_matches(engine, firm, dataset, submission))

    _with_schema(run)


def _described(finding: Finding) -> str:
    believed = finding.believed.replace("_", " ")
    source = finding.source.replace("_", " ")
    if finding.kind == MISSING:
        return f"not in {source}; {believed} has it at {finding.where}"
    if finding.kind == STALE:
        return f"no custodian has it; {source} lists it at {finding.where}"
    note = "" if finding.material else "  (within tolerance)"
    return (
        f"{finding.field}: {believed} {finding.believed_value}, "
        f"{source} {finding.value}{note}  {finding.where}"
    )


def _listed(item: Item) -> str:
    said = [f"[{item.severity}] {item.key}  {_described(item.finding)}"]
    if item.status != "open":
        said.append(f"    {item.status}")
    if item.reopened:
        said.append("    open again: closed before, and the data still differs")
    if item.assignee:
        said.append(f"    assigned to {item.assignee}")
    if item.note:
        said.append(f"    note: {item.note}")
    return "\n".join(said)


@reconcile_app.command("show")
def reconcile_show_command(
    firm: Firm,
    material: Annotated[
        bool, typer.Option("--material", help="Leave out what is within tolerance.")
    ] = False,
    every: Annotated[bool, typer.Option("--all", help="Include what is closed.")] = False,
) -> None:
    """List the open exceptions, the most severe first."""

    def run(engine: Engine) -> None:
        items = [i for i in worklist(engine, firm) if i.finding.material or not material]
        shown = [i for i in items if every or i.status == "open"]
        closed = sum(i.status != "open" for i in items)
        note = f", {closed} closed" if closed else ""
        typer.echo(
            f"{len(items) - closed} open exception{'' if len(items) - closed == 1 else 's'}{note}"
        )
        for item in shown:
            typer.echo(_listed(item))

    _with_schema(run)


rules_app = typer.Typer(no_args_is_help=True, help="Whom the firm believes.")
reconcile_app.add_typer(rules_app, name="rules")


@rules_app.command("show")
def reconcile_rules_show_command(firm: Firm) -> None:
    """Show whom the firm believes, first to last."""

    def run(engine: Engine) -> None:
        typer.echo(f"believed, first to last: {', '.join(shown_order(engine, firm))}")

    _with_schema(run)


@rules_app.command("set")
def reconcile_rules_set_command(
    firm: Firm,
    order: Annotated[
        str,
        typer.Option(
            "--order", help="custodian, crm and book_of_business, first to last; or default."
        ),
    ],
    who: Annotated[str | None, typer.Option("--by", help="Who is doing this.")] = None,
    why: Why = None,
) -> None:
    """Change whom the firm believes about account figures."""

    def run(engine: Engine) -> None:
        now = change_order(engine, firm, order, who, why)
        with engine.begin() as connection:
            measure_current(connection, find_firm(connection, firm))
        typer.echo(f"believed, first to last: {', '.join(now)}")

    _with_schema(run)


@reconcile_app.command("health")
def reconcile_health_command(firm: Firm) -> None:
    """How well the sources agree, for each submission the model was built from."""

    def run(engine: Engine) -> None:
        figures = trend(engine, firm)
        if not figures:
            typer.echo("nothing has been measured; standardize a submission first")
        for one in figures:
            share = f" ({one.agreeing / one.accounts:.1%})" if one.accounts else ""
            typer.echo(
                f"submission {one.submission_id}: {one.agreeing} of {one.accounts} accounts "
                f"agree{share}; believed: {', '.join(one.order)}"
            )
            for source in one.sources:
                typer.echo(
                    f"  {source['source']:<17} lacks {source['lacks']}, "
                    f"differs {source['differs']}, within rounding {source['rounding']}"
                    + (f", stale {source['stale']}" if source.get("stale") else "")
                )

    _with_schema(run)


ExceptionKey = Annotated[str, typer.Argument(help="As `reconcile show` names it.")]
By = Annotated[str, typer.Option("--by", help="Who is doing this.")]


def _record(firm: str, key: str, action: str, who: str, detail: str | None) -> None:
    def run(engine: Engine) -> None:
        record(engine, firm, key, action, who, detail)
        typer.echo(f"{key} {action}")

    _with_schema(run)


@reconcile_app.command("assign")
def reconcile_assign_command(
    key: ExceptionKey,
    firm: Firm,
    to: Annotated[str, typer.Option("--to", help="Who is to look into it.")],
    who: By,
) -> None:
    """Give an exception to someone."""
    _record(firm, key, ASSIGNED, who, to)


@reconcile_app.command("note")
def reconcile_note_command(
    key: ExceptionKey,
    firm: Firm,
    why: Annotated[str, typer.Option("--why", help="What explains it.")],
    who: By,
) -> None:
    """Explain an exception; it stays open."""
    _record(firm, key, NOTED, who, why)


@reconcile_app.command("accept")
def reconcile_accept_command(
    key: ExceptionKey,
    firm: Firm,
    why: Annotated[str, typer.Option("--why", help="Why it can stay as it is.")],
    who: By,
) -> None:
    """Close an exception as acceptable while its two values stay the same."""
    _record(firm, key, ACCEPTED, who, why)


@reconcile_app.command("fixed")
def reconcile_fixed_command(key: ExceptionKey, firm: Firm, who: By, why: Why = None) -> None:
    """Close an exception as corrected; a later submission that still shows it reopens it."""
    _record(firm, key, FIXED, who, why)


@reconcile_app.command("reopen")
def reconcile_reopen_command(key: ExceptionKey, firm: Firm, who: By, why: Why = None) -> None:
    """Take a closed exception up again."""
    _record(firm, key, REOPENED, who, why)


@reconcile_app.command("history")
def reconcile_history_command(key: ExceptionKey, firm: Firm) -> None:
    """Everything that was done about an exception."""

    def run(engine: Engine) -> None:
        entries = exception_history(engine, firm, key)
        if not entries:
            typer.echo("nothing has been recorded")
        for entry in entries:
            detail = f": {entry.detail}" if entry.detail else ""
            typer.echo(
                f"{entry.made_at:%Y-%m-%d %H:%M}  {entry.reviewer} {entry.action}{detail}"
                f"  (submission {entry.submission_id})"
            )

    _with_schema(run)


def _print_exception_scores(scores: ExceptionScores) -> None:
    for kind in scores.kinds:
        typer.echo(
            f"{kind.name}: {kind.found} of {kind.expected} found, "
            f"{len(kind.extra)} not in the answer key"
        )
        for account, _, source in kind.missed:
            typer.echo(f"  missed: {account} {source}")
        for account, _, source in kind.extra:
            typer.echo(f"  extra: {account} {source}")
    typer.echo(f"{scores.not_looked_for} entries of the answer key are not looked for")


@app.command(name="score-exceptions")
def score_exceptions_command(
    dataset: Annotated[
        Path, typer.Argument(help="The generated dataset whose exports/ was submitted.")
    ],
    firm: Firm,
) -> None:
    """Count the dataset's discrepancies that reconciliation found and missed."""

    def run(engine: Engine) -> None:
        _print_exception_scores(score_exceptions(engine, firm, dataset))

    _with_schema(run)


@workbook_app.command("write")
def workbook_write_command(
    firm: Firm,
    out: Annotated[Path, typer.Option("--out", help="The .xlsx file to write.")],
) -> None:
    """Write the household summary of the firm's model."""

    def run(engine: Engine) -> None:
        summary = summarize(engine, firm)
        write_workbook(summary, out)
        unassigned = len(summary.unassigned.accounts)
        typer.echo(
            f"wrote {out.name}: {len(summary.households)} households, total {summary.total:,.2f}"
        )
        if unassigned:
            typer.echo(f"{unassigned} open accounts belong to no household")

    _with_schema(run)


@workbook_app.command("exceptions")
def workbook_exceptions_command(
    firm: Firm,
    out: Annotated[Path, typer.Option("--out", help="The .xlsx file to write.")],
) -> None:
    """Write every exception, for the firm's own people."""

    def run(engine: Engine) -> None:
        made = exceptions_view(engine, firm)
        write_exceptions(made, out)
        still = sum(i.status == "open" for i in made.items)
        typer.echo(f"wrote {out.name}: {still} open, {len(made.items) - still} closed")

    _with_schema(run)


@workbook_app.command("changes")
def workbook_changes_command(
    firm: Firm,
    out: Annotated[Path, typer.Option("--out", help="The .xlsx file to write.")],
) -> None:
    """Write how the result differs from the files as sent."""

    def run(engine: Engine) -> None:
        made = what_changed(engine, firm)
        write_changes(made, out)
        typer.echo(
            f"wrote {out.name}: {len(made.figures)} accounts, {len(made.cleaned)} values cleaned, "
            f"{len(made.decided)} decisions"
        )

    _with_schema(run)


@firms_app.command("list")
def firms_command() -> None:
    """List every firm and how many submissions it has."""

    def run(engine: Engine) -> None:
        for name, submissions in list_firms(engine):
            noun = "submission" if submissions == 1 else "submissions"
            typer.echo(f"{name}: {submissions} {noun}")

    _with_schema(run)


@submissions_app.command("list")
def list_command(firm: Firm) -> None:
    """List a firm's submissions."""

    def run(engine: Engine) -> None:
        for submission in list_submissions(engine, firm):
            loaded = sum(f.outcome == "loaded" for f in submission.files)
            typer.echo(
                f"submission {submission.id}: {len(submission.files)} files, {loaded} loaded"
            )

    _with_schema(run)


@submissions_app.command("show")
def show_command(submission_id: int, firm: Firm) -> None:
    """Show each file of one submission."""

    def run(engine: Engine) -> None:
        submission = show_submission(engine, firm, submission_id)
        typer.echo(f"submission {submission.id} for {submission.firm}")
        _print(submission)

    _with_schema(run)


def _print_trace(trace: Trace) -> None:
    subject = ""
    for o in trace.origins:
        if o.subject != subject:
            subject = o.subject
            typer.echo(subject)
        sheet = f" [{o.sheet}]" if o.sheet else ""
        column = f"column {o.column}" if o.column else "report date line"
        where = f"{o.original!r}  {o.file}{sheet} row {o.row_number}, {column}"
        if o.chosen:
            typer.echo(f"  {o.fact}: {o.value}  <- {where}")
        else:
            typer.echo(f"      also in {o.source}, not used: {where}")


@trace_app.command("value")
def value_command(
    kind: Annotated[str, typer.Argument(help=" | ".join(KINDS))],
    key: Annotated[
        str,
        typer.Argument(help="An account number, contact id, household id or symbol."),
    ],
    firm: Firm,
    fact: Annotated[str | None, typer.Option(help="Show only this fact, such as type.")] = None,
) -> None:
    """Show the cell behind every value of one account, client, household or security."""

    def run(engine: Engine) -> None:
        found = trace_value(engine, firm, kind, key, fact)
        _print_trace(found)
        if decided := decisions_behind(engine, firm, found):
            typer.echo("decided about these rows")
            for entry in decided:
                why = f": {entry.why}" if entry.why else ""
                typer.echo(f"  {entry.who}, {entry.action}{why}")
                typer.echo(f"      {entry.subject}")

    _with_schema(run)


def _shown(value: object) -> str:
    """A clean value for reading: the parts of a name or address, or that there is none."""
    if isinstance(value, dict):
        # JSON storage does not keep the order of the parts.
        order = (*Name._fields, *Address._fields)
        parts = sorted(value.items(), key=lambda part: order.index(part[0]))
        return ", ".join(f"{part} {text}" for part, text in parts if text) or "(no value)"
    return "(no value)" if value is None else str(value)


def _print_row(row: RowTrace) -> None:
    sheet = f" [{row.sheet}]" if row.sheet else ""
    typer.echo(f"{row.file}{sheet} row {row.row_number} (submission {row.submission_id})")
    role = row.role or "not classified: the file has no recognized layout"
    typer.echo(f"role: {role}" + (f" ({row.role_reason})" if row.role_reason else ""))
    typer.echo("cells:")
    for number, cell in enumerate(row.cells, 1):
        filled = f"  (takes the value of row {cell.filled_from})" if cell.filled_from else ""
        typer.echo(f"  {cell.column or number}: {cell.text!r}{filled}")
    if row.values:
        typer.echo("clean values:")
        for clean in row.values:
            flags = f"  ({', '.join(clean.flags)})" if clean.flags else ""
            typer.echo(f"  {clean.column}: {_shown(clean.value)}{flags}")
    if row.became:
        typer.echo("became:")
        for became in row.became:
            parts = [", ".join(became.facts)] if became.facts else []
            if became.not_used:
                parts.append(f"also states, not used: {', '.join(became.not_used)}")
            typer.echo(f"  {became.entity}: {'; '.join(parts)}")
    if row.reason:
        typer.echo(f"not fully used: {row.reason}")
    if row.repeats:
        typer.echo(f"first seen: {row.repeats}")


@trace_app.command("row")
def row_command(
    file: Annotated[str, typer.Argument(help="The file's path as submitted.")],
    row_number: Annotated[int, typer.Argument(metavar="ROW")],
    firm: Firm,
    sheet: Annotated[str | None, typer.Option(help="The sheet of a workbook.")] = None,
    submission: Annotated[
        int | None, typer.Option(help="Default: the latest one holding the file.")
    ] = None,
) -> None:
    """Show one source row: its cells, its clean values and the facts it became."""

    def run(engine: Engine) -> None:
        _print_row(trace_row(engine, firm, file, row_number, sheet, submission))

    _with_schema(run)


def _print_row_report(report: RowReport, show_rows: bool) -> None:
    typer.echo(f"submission {report.submission_id} for {report.firm}")
    for file in report.files:
        source = f" ({file.source})" if file.source else ""
        if file.outcome != "loaded":
            why = f": {file.detail}" if file.detail else ""
            typer.echo(f"{file.path}{source}: not loaded, {file.outcome}{why}")
            continue
        typer.echo(f"{file.path}{source}: {len(file.rows)} rows read")
        for count in counts(file.rows):
            why = f": {count.reason}" if count.reason else ""
            typer.echo(f"  {len(count.rows):>6}  {count.category}{why}")
            if show_rows:
                typer.echo(f"          {row_ranges(count.rows)}")
    typer.echo("by source")
    for name, files, categories in by_source(report.files):
        noun = "file" if files == 1 else "files"
        listed = ", ".join(f"{n} {category}" for category, n in sorted(categories.items()))
        total = sum(categories.values())
        typer.echo(
            f"  {name or 'unknown source'}: {files} {noun}, {total} rows read"
            + (f" ({listed})" if listed else "")
        )


def _print_attention(found: Attention, show_rows: bool) -> None:
    typer.echo("values standardized (changed from how they were written)")
    files: dict[str, list[str]] = {}
    for item in found.changed:
        files.setdefault(item.file, []).append(f"{item.column} {item.count}")
    for path, columns in files.items():
        typer.echo(f"  {path}: {', '.join(columns)}")

    typer.echo(f"flagged values: {len(found.flagged)}")
    for flag, n in found.flag_counts:
        typer.echo(f"  {n:>6}  {flag}: {MEANINGS.get(flag, flag)}")
    if show_rows:
        for value in found.flagged:
            where = place(value.file, value.sheet, value.row_number)
            flags = ", ".join(value.flags)
            typer.echo(f"      {where}, {value.column}: {value.original!r} ({flags})")

    typer.echo(f"missing required facts: {len(found.missing)}")
    lacking = Counter((m.entity, m.fact) for m in found.missing)
    for (entity, fact), n in sorted(lacking.items()):
        typer.echo(f"  {n:>6}  {entity} without {fact.replace('_', ' ')}")
    if show_rows:
        for m in found.missing:
            source = f"  (from {m.where})" if m.where else ""
            typer.echo(f"      {m.thing}: no {m.fact.replace('_', ' ')}{source}")

    disagreeing = [r for r in found.repeats if not r.copy]
    copies = [r for r in found.repeats if r.copy]
    typer.echo(f"repeated keys: {len(disagreeing)} disagreeing, {len(copies)} adding nothing")
    for repeat in [*disagreeing, *(copies if show_rows else [])]:
        typer.echo(f"  {repeat.where}: {repeat.reason} (first: {repeat.first})")


def _save(path: Path, page: str, overwrite: bool) -> None:
    try:
        with path.open("wb" if overwrite else "xb") as handle:
            handle.write(page.encode("utf-8"))
    except FileExistsError:
        typer.echo(f"error: {path} exists; use --overwrite to replace it", err=True)
        raise typer.Exit(EXIT_ERROR) from None
    except OSError as error:
        typer.echo(f"error: cannot write {path}: {error.strerror}", err=True)
        raise typer.Exit(EXIT_ERROR) from None


@app.command(name="report")
def report_command(
    submission_id: int,
    firm: Firm,
    rows: Annotated[bool, typer.Option(help="List the rows behind every count.")] = False,
    out: Annotated[
        Path | None, typer.Option(help="Save the whole report as an HTML page instead.")
    ] = None,
    overwrite: Annotated[bool, typer.Option(help="Replace the --out file if it exists.")] = False,
) -> None:
    """Account for every row of a standardized submission, and say what needs attention."""

    def run(engine: Engine) -> None:
        accounted = report_rows(engine, firm, submission_id)
        attention = report_attention(engine, firm, submission_id)
        if out is None:
            _print_row_report(accounted, rows)
            _print_attention(attention, rows)
            return
        _save(out, render(accounted, attention), overwrite)
        typer.echo(f"report written to {out}")

    _with_schema(run)


def _print_check(found: RowsAndLineage) -> None:
    typer.echo(f"submission {found.submission_id} for {found.firm}, against the answer key")
    typer.echo(f"rows: {found.rows_expected} in the answer key, {len(found.lost)} lost")
    for line in found.lost:
        typer.echo(f"  {line}")
    typer.echo(f"data rows the answer key does not have: {len(found.unknown)}")
    for line in found.unknown:
        typer.echo(f"  {line}")
    typer.echo(f"citations: {found.citations} checked, {len(found.misplaced)} misplaced")
    for line in found.misplaced:
        typer.echo(f"  {line}")
    typer.echo(f"facts in the model: {found.facts}, {len(found.uncited)} citing no row")
    for line in found.uncited:
        typer.echo(f"  {line}")


def _print_values(values: Values) -> None:
    totals = values.totals
    listed = ", ".join(f"{totals[name]} {name}" for name in OUTCOMES)
    typer.echo(f"values: {totals.total()} scored: {listed}")
    if values.without_truth:
        typer.echo(f"  {values.without_truth} not scored: the truth holds nothing to compare with")
    typer.echo(f"by column ({' / '.join(OUTCOMES)})")
    for column in values.columns:
        counted = " / ".join(str(column.outcomes[name]) for name in OUTCOMES)
        typer.echo(f"  {column.source}  {column.file}, {column.column}: {counted}")
    typer.echo(f"wrong values: {len(values.wrong)}")
    for item in values.wrong:
        expected = " or ".join(_shown(v) for v in item.expected) or "nothing"
        typer.echo(
            f"  {item.where}: {item.original!r} read as {_shown(item.read)}, expected {expected}"
        )


@app.command(name="score")
def score_command(
    submission_id: int,
    dataset: Annotated[
        Path, typer.Argument(help="The generated dataset whose exports/ was submitted.")
    ],
    firm: Firm,
) -> None:
    """Check and score a standardized submission of a synthetic dataset against its answer key."""

    def run(engine: Engine) -> None:
        _print_check(check_rows_and_lineage(engine, firm, submission_id, dataset))
        _print_values(score_values(engine, firm, submission_id, dataset))

    _with_schema(run)
