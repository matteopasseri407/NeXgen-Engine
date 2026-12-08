"""Contract: every command the 4.0.0 changelog declares removed answers with one line, not "invalid choice".

The list is read from the changelog itself, so a command added to that section without its line fails here.
`mcp bridge`, `quota` and `usage` are added by hand: the section names them in other words.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "03-INFRA" / "scripts"))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import conventions, main  # noqa: E402 - sys.path shim for cloned checkout


def _declared_removed() -> list[tuple[str, ...]]:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    release = text.split("## [4.0.0]", 1)[1].split("\n## [", 1)[0]
    removed = release.split("### Removed", 1)[1].split("\n### ", 1)[0]
    commands = [tuple(word for word in found.split() if word != "...")
                for found in re.findall(r"`nexgen ([^`]+)`", removed)]
    commands += [(name,) for name in re.findall(r"`(bootstrap-alerts)` command", removed)]
    return commands


EXTRA = [("mcp", "bridge"), ("mcp", "bridge", "start"), ("quota",), ("usage",)]


def test_the_changelog_section_is_still_readable():
    declared = _declared_removed()

    for command in (("council",), ("local", "sup"), ("tool", "usage"), ("bootstrap-alerts",)):
        assert command in declared


@pytest.mark.parametrize("argv", sorted(set(_declared_removed() + EXTRA)), ids=" ".join)
@pytest.mark.parametrize("extra", [[], ["--json"]], ids=["bare", "with-flag"])
def test_a_removed_command_answers_with_one_line_and_exit_2(argv, extra, capsys):
    i18n.set_language("en")
    try:
        code = main([*argv, *extra])
    finally:
        i18n.set_language(None)
    out, err = capsys.readouterr()

    assert code == 2
    assert out == ""
    assert len(err.strip().splitlines()) == 1
    assert "removed" in err


def test_a_removed_command_is_declared_as_one_that_changes_nothing():
    """So a bot that previews or asks for JSON knows there is nothing to preview."""
    for command in (("usage",), ("bootstrap-alerts",), ("mcp", "bridge"), ("tool", "quota"), ("tool", "usage")):
        assert command in conventions.HIDDEN_READS


@pytest.mark.parametrize("argv, real, gone", [
    (["synk"], "sync", ["council", "quota", "models", "openclaw", "usage", "bootstrap-alerts"]),
    (["mcp", "synk"], "target", ["bridge"]),
    (["tool", "synk"], "now", ["chrome", "quota", "usage", "update-notifier"]),
], ids=["top", "mcp", "tool"])
def test_a_wrong_verb_is_not_offered_a_removed_one(argv, real, gone, capsys):
    i18n.set_language("en")
    try:
        with pytest.raises(SystemExit) as stopped:
            main(argv)
    finally:
        i18n.set_language(None)
    err = capsys.readouterr().err

    assert stopped.value.code == 2
    offered = err.split("choose from", 1)[1].strip().rstrip(")").split(", ")
    assert real in offered
    assert not set(gone) & {name.strip("'") for name in offered}
