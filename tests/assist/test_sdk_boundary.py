"""Only ``assist/`` may use the AI service's SDK, so there is one path to the service (E18-S1)."""

import ast
from pathlib import Path

import onboardkit

PACKAGE = Path(onboardkit.__file__).parent
SDK = "anthropic"


def imports_sdk(source: str) -> bool:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] == SDK for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == SDK:
            return True
    return False


def test_the_scanner_catches_every_import_form() -> None:
    assert imports_sdk("import anthropic")
    assert imports_sdk("def f():\n    from anthropic.types import Message")
    assert not imports_sdk("from onboardkit.assist.payload import mask")


def test_nothing_outside_assist_imports_the_sdk() -> None:
    outside = [p for p in PACKAGE.rglob("*.py") if p.relative_to(PACKAGE).parts[0] != "assist"]
    assert len(outside) > 50
    assert [p for p in outside if imports_sdk(p.read_text(encoding="utf-8"))] == []
