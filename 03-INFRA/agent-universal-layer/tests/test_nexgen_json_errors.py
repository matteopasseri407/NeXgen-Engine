"""Every `--json` command prints one valid JSON object on stdout even when manifests are empty or invalid."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.cli import main as cli_main  # noqa: E402


@pytest.mark.parametrize("bad_content", ["", "servers:\n  broken: [unclosed\n"])
def test_mcp_plan_json_reports_structured_error_on_bad_manifest(sandbox, capsys, bad_content):
    (sandbox.mcp_dir / "manifest.yaml").write_text(bad_content, encoding="utf-8")

    rc = cli_main(["mcp", "plan", "--json"])

    assert rc != 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["ok"] is False
    assert payload["error"]
    assert payload["remedy"]


_JSON_COMMANDS: list[list[str]] = [
    ["mcp", "plan", "--json"],
    ["skills", "list", "--json"],
    ["skill", "list", "--json"],
    ["plan", "--json"],
    ["sync", "--dry-run", "--json"],
    ["sync", "--json"],
    ["doctor", "--json"],
    ["doctor", "--json", "--summary"],
    ["info", "--json"],
    ["status", "--json"],
    ["secret", "status", "--json"],
    ["team", "plan", "--json"],
    ["team", "offer", "--json"],
    ["orca", "plan", "--json"],
    ["vault", "push", "--dry-run", "--json"],
    ["vault", "map", "--json"],
    ["mcp", "add", "x", "--command", "echo", "--dry-run", "--json"],
    ["mcp", "target", "x", "--cli", "codex", "off", "--json"],
    ["mcp", "remove", "x", "--json"],
    ["skill", "target", "x", "--cli", "codex", "off", "--json"],
    ["maintainer", "status", "--json"],
    ["tool", "now", "--json"],
    ["local", "status", "--json"],
]


@pytest.mark.parametrize("argv", _JSON_COMMANDS, ids=lambda a: " ".join(a))
def test_every_json_command_emits_single_json_object_on_broken_manifests(sandbox, monkeypatch, capsys, argv):
    """No `--json` command may leave stdout empty or print non-JSON when manifests are broken."""
    (sandbox.mcp_dir / "manifest.yaml").write_text("servers:\n  broken: [unclosed\n", encoding="utf-8")
    (sandbox.skills_dir / "skills.manifest.yaml").write_text("skills:\n  broken: [unclosed\n", encoding="utf-8")
    monkeypatch.setenv("NEXGEN_LANG", "en")
    monkeypatch.setenv("ORCA_CLI_COMMAND", str(sandbox.home / "no-orca"))

    rc = cli_main(argv)
    captured = capsys.readouterr()
    assert isinstance(rc, int)
    parsed = json.loads(captured.out)
    assert isinstance(parsed, dict)
