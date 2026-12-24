"""Sibling modules reach each other only through public names."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

NYX_DIR = Path(__file__).resolve().parents[1] / "nyx"
PACKAGE = "nyx"


def _is_private(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def private_sibling_uses(source: str) -> list[str]:
    """Return one description per private name taken from a sibling ``nyx`` module."""
    tree = ast.parse(source)
    found: list[str] = []
    aliases: set[str] = set()
    package_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            from_package = (node.level == 1 and not module) or (
                node.level == 0 and module == PACKAGE
            )
            from_sibling = (node.level == 1 and module) or (
                node.level == 0 and module.startswith(f"{PACKAGE}.")
            )
            for alias in node.names:
                if from_package:
                    aliases.add(alias.asname or alias.name)
                elif from_sibling and _is_private(alias.name):
                    found.append(f"{node.lineno}: imports {alias.name} from {module}")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if not alias.name.startswith(f"{PACKAGE}."):
                    continue
                if alias.asname:
                    aliases.add(alias.asname)
                else:
                    package_names.add(PACKAGE)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute) or not _is_private(node.attr):
            continue
        base = node.value
        if isinstance(base, ast.Name) and base.id in aliases:
            found.append(f"{node.lineno}: accesses {base.id}.{node.attr}")
        elif (
            isinstance(base, ast.Attribute)
            and isinstance(base.value, ast.Name)
            and base.value.id in package_names
        ):
            found.append(f"{node.lineno}: accesses {base.value.id}.{base.attr}.{node.attr}")
    return sorted(found)


def test_no_module_uses_a_private_name_of_a_sibling() -> None:
    offenders = {
        path.name: uses
        for path in sorted(NYX_DIR.glob("*.py"))
        if (uses := private_sibling_uses(path.read_text(encoding="utf-8")))
    }
    assert offenders == {}


@pytest.mark.parametrize(
    "snippet",
    [
        "from .state import _identity",
        "from nyx.state import _identity",
        "from .models import safe_text, _keys",
        "from .state import _identity as identity",
        "from . import state\nstate._OMITTED",
        "from nyx import state\nstate._is_reparse_or_link(path, details)",
        "import nyx.state as account\naccount._save_configuration",
        "from . import _native_claim\n_native_claim._identity(details)",
        "import nyx.state\nnyx.state._OMITTED",
    ],
)
def test_checker_reports_each_private_sibling_form(snippet: str) -> None:
    assert private_sibling_uses(snippet) != []


@pytest.mark.parametrize(
    "snippet",
    [
        "from ._native_claim import NativeClaim",
        "from nyx._native_claim import NativeClaim",
        "from . import state\nstate.OMITTED",
        "class Holder:\n    def method(self):\n        return self._private",
        "from . import state\nother._private\nstate.public",
        "import os\nos._exit(1)",
        "from os import _exit",
        "from .state import __version__",
    ],
)
def test_checker_accepts_public_and_unrelated_uses(snippet: str) -> None:
    assert private_sibling_uses(snippet) == []
