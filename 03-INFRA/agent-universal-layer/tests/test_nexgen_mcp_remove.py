"""`nexgen mcp remove`: take one server out of the manifest, with a backup.

There was no way to do it: `mcp drop` ends a trial and `retired_servers` is the
cross-CLI tombstone, but nothing deleted a declaration. A bot asked from a chat
needs exactly that, without a prompt, and the manifest must still load when the
last server leaves.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.cli import build_parser  # noqa: E402
from nexgen_core.config import load_mcp_manifest  # noqa: E402
from nexgen_core.mcp_add import remove_server  # noqa: E402


def _manifest(sandbox) -> Path:
    return sandbox.mcp_dir / "manifest.yaml"


def test_remove_drops_the_entry_and_keeps_the_rest(sandbox):
    before = load_mcp_manifest(_manifest(sandbox))["servers"]
    assert set(before) == {"fake-stdio-tool", "fake-http-api", "fake-cross-os-tool", "fake-codex-only"}

    code, message, payload = remove_server(
        "fake-http-api", home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    after = load_mcp_manifest(_manifest(sandbox))["servers"]
    assert set(after) == set(before) - {"fake-http-api"}
    assert after["fake-stdio-tool"] == before["fake-stdio-tool"]
    assert payload == {
        "name": "fake-http-api",
        "removed": True,
        "changed": True,
        "needs_sync": True,
        "dry_run": False,
    }
    assert len(list(sandbox.mcp_dir.glob("manifest.yaml.bak-*"))) == 1


def test_remove_the_last_server_leaves_a_manifest_that_loads(sandbox):
    manifest = _manifest(sandbox)
    manifest.write_text(
        "schema_version: 1\nservers:\n  only-one:\n    transport: stdio\n    command: fake-cmd\n",
        encoding="utf-8",
    )

    code, message, _payload = remove_server("only-one", home=sandbox.home, vault_data=sandbox.vault)

    assert code == 0, message
    assert load_mcp_manifest(manifest)["servers"] == {}
    assert "servers: {}" in manifest.read_text(encoding="utf-8")


def test_remove_unknown_server_is_refused(sandbox):
    before = sandbox.tree_snapshot()

    code, message, payload = remove_server("no-such-server", home=sandbox.home, vault_data=sandbox.vault)

    assert code == 2
    assert payload is None
    assert "no-such-server" in message
    assert sandbox.tree_snapshot() == before


def test_remove_dry_run_writes_nothing(sandbox):
    before = sandbox.tree_snapshot()

    code, message, payload = remove_server(
        "fake-codex-only", dry_run=True, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    assert payload["changed"] is True
    assert payload["dry_run"] is True
    assert sandbox.tree_snapshot() == before
    assert "fake-codex-only" in load_mcp_manifest(_manifest(sandbox))["servers"]


def test_the_command_is_wired_and_prints_json(sandbox, capsys):
    args = build_parser().parse_args(["mcp", "remove", "fake-codex-only", "--json"])

    assert args.func(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["name"] == "fake-codex-only"
    assert payload["changed"] is True
    assert "fake-codex-only" not in load_mcp_manifest(_manifest(sandbox))["servers"]
