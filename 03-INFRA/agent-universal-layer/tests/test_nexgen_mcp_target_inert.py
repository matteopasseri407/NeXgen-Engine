"""`mcp target ... on` answers about what the CLI gets, not about the `targets` list alone.

A server that is listed but neither core nor enabled (or `enabled: false`) is
mounted nowhere, and the panel shows it off. `target on` read only the list and
said "already on", so the switch could never be turned on.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.config import load_mcp_manifest  # noqa: E402
from nexgen_core.mcp_add import set_server_target  # noqa: E402
from nexgen_core.mcp_placement import ABSENT, CLIS, place  # noqa: E402


def _manifest(sandbox) -> Path:
    return sandbox.mcp_dir / "manifest.yaml"


def _mounted(sandbox, name: str) -> list[str]:
    entry = load_mcp_manifest(_manifest(sandbox))["servers"][name]
    return [cli for cli in CLIS if place(entry, cli).kind != ABSENT]


@pytest.mark.parametrize("switch_line", ["", "    enabled: false\n"], ids=["inert", "disabled"])
def test_on_mounts_a_server_that_was_mounted_nowhere_for_that_cli_only(sandbox, switch_line):
    manifest = _manifest(sandbox)
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + "  fake-asleep:\n    transport: stdio\n    command: fake-cmd\n    targets: [claude, codex]\n" + switch_line,
        encoding="utf-8",
    )
    assert _mounted(sandbox, "fake-asleep") == []

    code, message, preview = set_server_target(
        "fake-asleep", "claude", True, dry_run=True, home=sandbox.home, vault_data=sandbox.vault,
    )
    assert code == 0, message
    assert (preview["before"], preview["changed"]) == (False, True)

    code, message, payload = set_server_target(
        "fake-asleep", "claude", True, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    assert payload["changed"] is True
    assert _mounted(sandbox, "fake-asleep") == ["claude"], "the other CLIs stay as they were: off"


def test_on_for_a_mounted_server_is_still_nothing_to_do(sandbox):
    manifest = _manifest(sandbox)
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + "  fake-awake:\n    transport: stdio\n    command: fake-cmd\n    enabled: true\n    targets: [claude]\n",
        encoding="utf-8",
    )
    before = manifest.read_text(encoding="utf-8")

    code, message, payload = set_server_target(
        "fake-awake", "claude", True, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    assert payload["changed"] is False
    assert manifest.read_text(encoding="utf-8") == before


def test_on_that_could_not_mount_it_is_refused_and_writes_nothing(sandbox):
    manifest = _manifest(sandbox)
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + "  fake-typo:\n    transport: stdio\n    command: fake-cmd\n    exposure: eagre\n    targets: [claude]\n",
        encoding="utf-8",
    )
    before = manifest.read_text(encoding="utf-8")

    code, message, payload = set_server_target(
        "fake-typo", "claude", True, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert (code, payload) == (2, None)
    assert "fake-typo" in message
    assert manifest.read_text(encoding="utf-8") == before
