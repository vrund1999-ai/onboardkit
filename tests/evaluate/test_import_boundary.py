"""The pipeline never reads an answer key: only the evaluation package does (E16-S1)."""

import ast
from pathlib import Path

import onboardkit

PACKAGE = Path(onboardkit.__file__).parent
PIPELINE = (
    "api",
    "screen",
    "assist",
    "db",
    "ingest",
    "lineage",
    "mapping",
    "matching",
    "model",
    "reconcile",
    "report",
    "review",
    "standardize",
)
FORBIDDEN = {"evaluate", "answer_keys", "datagen"}


def reached(source: str) -> set[str]:
    """The forbidden package names any import in ``source`` mentions."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(part for alias in node.names for part in alias.name.split("."))
        elif isinstance(node, ast.ImportFrom):
            names.update((node.module or "").split("."))
            names.update(alias.name for alias in node.names)
    return names & FORBIDDEN


def test_the_scanner_catches_every_import_form() -> None:
    assert reached("import onboardkit.evaluate.check")
    assert reached("from onboardkit import evaluate")
    assert reached("def f():\n    from onboardkit.datagen.answer_keys.writer import read_table")
    assert not reached("from onboardkit.ingest.files import SubmissionError")


def test_no_pipeline_package_imports_the_evaluation_code() -> None:
    checked = 0
    for folder in PIPELINE:
        for path in sorted((PACKAGE / folder).rglob("*.py")):
            assert reached(path.read_text(encoding="utf-8")) == set(), path
            checked += 1
    assert checked > 20
