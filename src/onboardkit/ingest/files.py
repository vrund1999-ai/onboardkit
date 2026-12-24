"""Find the files of a submission folder and identify each one."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from onboardkit.ingest.read import UnreadableFileError
from onboardkit.ingest.recognize import recognize
from onboardkit.model.tables import SOURCE_KINDS

ANSWER_KEY_FOLDER = "truth"


class SubmissionError(Exception):
    """A submission that cannot be accepted at all."""


@dataclass(frozen=True)
class SubmittedFile:
    path: str  # relative to the submission folder, with "/" separators
    sha256: str
    size_bytes: int
    source: str | None
    layout: str | None
    problem: str | None = None  # "unrecognized" or "unreadable"
    detail: str = ""


def _digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _identify(path: Path, relative: str, stated: str | None) -> SubmittedFile:
    source, layout, problem, detail = stated, None, None, ""
    try:
        recognition = recognize(path)
    except UnreadableFileError as error:
        problem, detail = "unreadable", str(error)
    else:
        if stated is None:
            source, layout = recognition.source, recognition.layout
            if source is None:
                problem, detail = "unrecognized", recognition.reason
        elif recognition.source == stated:
            layout = recognition.layout
    return SubmittedFile(
        relative, _digest(path), path.stat().st_size, source, layout, problem, detail
    )


def scan(folder: Path, sources: Mapping[str, str] | None = None) -> list[SubmittedFile]:
    """Every file under ``folder``, sorted by path. ``sources`` states a file's source by hand."""
    stated = dict(sources or {})
    if not folder.is_dir():
        raise SubmissionError(f"{folder} is not a folder")
    paths = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file()}
    parts = {part.lower() for relative in paths for part in relative.split("/")[:-1]}
    if ANSWER_KEY_FOLDER in parts | {folder.resolve().name.lower()}:
        raise SubmissionError(
            f"{folder} holds an answer key ({ANSWER_KEY_FOLDER}/); submit its exports/ folder"
        )
    if not paths:
        raise SubmissionError(f"{folder} holds no files")
    if unknown := sorted(set(stated) - set(paths)):
        raise SubmissionError(f"a source is stated for files that are not there: {unknown}")
    if wrong := sorted(set(stated.values()) - set(SOURCE_KINDS)):
        raise SubmissionError(f"unknown source {wrong}; use one of {', '.join(SOURCE_KINDS)}")
    return [_identify(paths[name], name, stated.get(name)) for name in sorted(paths)]


def fingerprint(files: list[SubmittedFile]) -> str:
    """The same files, contents and sources give the same value."""
    lines = sorted(f"{f.path}\t{f.sha256}\t{f.source or ''}" for f in files)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
