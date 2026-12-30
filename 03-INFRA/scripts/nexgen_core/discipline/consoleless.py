"""Launches that leave the child with no console: on Windows that is what puts windows on the screen.

A child started with `detached: true` (Node) or the detached creation flag (Python) gets no console to hand down, so
every console program below it opens a visible one of its own, whatever `windowsHide` says. The existing ones
stay; a new one is refused. Tests are judged too: a test is what filled a screen.
"""
from __future__ import annotations

import ast
import re

from .config import Config
from .gitutil import Change
from .violations import Violation, selected

MARKER = "nexgen: allow"
PYTHON_FLAG = "DETACHED_PROCESS"
NODE_EXT = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts")
NODE_DETACHED = re.compile(r"^(?!\s*(?://|/?\*)).*\bdetached\s*:\s*true\b")


def _python_lines(source: str) -> list[int]:
    """Where the code (not a docstring or a comment) names the flag."""
    try:
        tree = ast.parse(source)
    except SyntaxError:  # nexgen: allow reason="a file that does not parse starts nothing"
        return []
    return sorted({node.lineno for node in ast.walk(tree)
                   if (isinstance(node, ast.Attribute) and node.attr == PYTHON_FLAG)
                   or (isinstance(node, ast.Name) and node.id == PYTHON_FLAG)})


def consoleless_lines(path: str, source: str | None) -> list[int]:
    """Lines of `source` that ask for a child with no console and carry no `nexgen: allow` note."""
    lines = (source or "").splitlines()
    if path.lower().endswith(".py"):
        found = _python_lines(source or "")
    else:
        found = [number for number, line in enumerate(lines, 1) if NODE_DETACHED.match(line)]
    return [number for number in found if MARKER not in "\n".join(lines[max(number - 2, 0):number])]


def check_consoleless(changes: list[Change], cfg: Config) -> list[Violation]:
    """One violation for each file that has more such launches than it had."""
    found = []
    for change in changes:
        if not selected(change, cfg, (".py", *NODE_EXT)):
            continue
        now = consoleless_lines(change.path, change.new)
        before = consoleless_lines(change.old_path or change.path, change.old)
        if len(now) > len(before):
            found.append(Violation(change.path, f"{len(now) - len(before)} new launch(es) that leave the child with no "
                                   f"console (lines {', '.join(map(str, now))}): on Windows every console program below "
                                   "it opens a window. In Python use `**processes.detached_kwargs()`; in Node keep "
                                   "`windowsHide: true` and write `detached: process.platform !== 'win32'`; or explain "
                                   'on that line or the one above with `nexgen: allow reason="..."`.', "consoleless"))
    return found
