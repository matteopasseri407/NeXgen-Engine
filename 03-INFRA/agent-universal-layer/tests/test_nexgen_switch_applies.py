"""A switch that works: `mcp target`, `skills target`, `mcp remove` and `mcp add` align what they touched.

Before, each of them changed the manifest and answered `needs_sync: true`, and the CLI saw nothing until
somebody ran `nexgen sync`. A person flipping a switch expects the switch to do something, so the command
now aligns the one thing it changed and says so in `applied`, with the reason and the remedy when it could not.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import apply_change, i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import main  # noqa: E402 - sys.path shim for cloned checkout


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _run(capsys, *argv: str) -> tuple[int, dict]:
    code = main([*argv, "--json"])
    out = capsys.readouterr().out
    return code, json.loads(out)


def _codex_config(sandbox) -> Path:
    return sandbox.home / ".codex" / "config.toml"


def test_mcp_target_off_aligns_the_one_cli_it_touched(sandbox, capsys):
    code, reply = _run(capsys, "mcp", "target", "fake-stdio-tool", "--cli", "codex", "off")
    assert code == 0, reply
    assert reply["changed"] is True
    assert reply["applied"] is True
    assert reply["needs_sync"] is False
    assert _codex_config(sandbox).exists(), "the CLI's own config was written, not just the manifest"
    assert "fake-stdio-tool" not in _codex_config(sandbox).read_text(encoding="utf-8")


def test_no_sync_leaves_the_cli_alone_and_says_what_to_run(sandbox, capsys):
    code, reply = _run(capsys, "mcp", "target", "fake-stdio-tool", "--cli", "codex", "off", "--no-sync")
    assert code == 0
    assert reply["changed"] is True
    assert reply["applied"] is False
    assert reply["needs_sync"] is True
    assert "nexgen sync" in reply["remedy"]
    assert not _codex_config(sandbox).exists()


def test_dry_run_changes_and_aligns_nothing(sandbox, capsys):
    before = (sandbox.mcp_dir / "manifest.yaml").read_text(encoding="utf-8")
    code, reply = _run(capsys, "mcp", "target", "fake-stdio-tool", "--cli", "codex", "off", "--dry-run")
    assert code == 0
    assert reply["applied"] is False
    assert reply["dry_run"] is True
    assert (sandbox.mcp_dir / "manifest.yaml").read_text(encoding="utf-8") == before
    assert not _codex_config(sandbox).exists()


def test_a_request_that_changes_nothing_aligns_nothing(sandbox, capsys):
    manifest = sandbox.mcp_dir / "manifest.yaml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        "  fake-stdio-tool:\n", "  fake-stdio-tool:\n    enabled: true\n"), encoding="utf-8")
    code, reply = _run(capsys, "mcp", "target", "fake-stdio-tool", "--cli", "codex", "on")
    assert code == 0
    assert reply["changed"] is False
    assert reply["needs_sync"] is False
    assert not _codex_config(sandbox).exists()


def test_an_alignment_that_fails_says_why_and_what_to_run(sandbox, capsys, monkeypatch):
    def boom(self, write=False):
        raise RuntimeError("config.toml is locked by another program")

    monkeypatch.setattr("nexgen_core.renderer.McpRenderer.render_codex", boom)
    code, reply = _run(capsys, "mcp", "target", "fake-stdio-tool", "--cli", "codex", "off")
    assert code == 0, "the manifest change itself succeeded"
    assert reply["changed"] is True
    assert reply["applied"] is False
    assert reply["needs_sync"] is True
    assert "locked by another program" in reply["reason"]
    assert "nexgen sync" in reply["remedy"]


def test_mcp_remove_aligns_every_cli(sandbox, capsys):
    code, reply = _run(capsys, "mcp", "remove", "fake-stdio-tool")
    assert code == 0, reply
    assert reply["applied"] is True
    assert reply["needs_sync"] is False


def test_the_plain_sentence_says_what_was_applied(sandbox, capsys):
    assert main(["mcp", "target", "fake-stdio-tool", "--cli", "codex", "off"]) == 0
    out = capsys.readouterr().out
    assert "codex" in out and "Run 'nexgen sync'" not in out


def test_the_plain_sentence_names_the_remedy_when_not_applied(sandbox, capsys):
    assert main(["mcp", "target", "fake-stdio-tool", "--cli", "codex", "off", "--no-sync"]) == 0
    assert "nexgen sync" in capsys.readouterr().out


def test_the_helper_reports_a_missing_renderer_as_not_applied(sandbox):
    outcome = apply_change.align_mcp("not-a-cli", home=sandbox.home, vault_data=sandbox.vault)
    assert outcome["applied"] is False
    assert "nexgen sync" in outcome["remedy"]


def test_skills_target_aligns_the_views_it_touched(sandbox, capsys):
    code, reply = _run(capsys, "skills", "target", "fake-skill-a", "--cli", "codex", "off")
    assert code == 0, reply
    assert reply["changed"] is True
    assert reply["applied"] is True
    assert reply["needs_sync"] is False
    assert not (sandbox.home / ".codex" / "skills" / "fake-skill-a").exists()


def test_skills_target_no_sync_keeps_the_view_until_sync(sandbox, capsys):
    code, reply = _run(capsys, "skills", "target", "fake-skill-a", "--cli", "codex", "off", "--no-sync")
    assert code == 0
    assert reply["applied"] is False and reply["needs_sync"] is True
    assert "nexgen sync" in reply["remedy"]
