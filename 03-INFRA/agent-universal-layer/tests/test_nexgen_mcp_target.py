"""`nexgen mcp target`: one server on or off for one CLI, in the manifest only.

The rule the command exists for: a bot asked from a chat turns a connector off
for one CLI, without a prompt and without rewriting the entry. Only the
`targets` list of that server moves; every other byte of its declaration, and
every other entry, stays where it was. The change reaches the CLI at the next
sync, so the command says so instead of pretending it rendered anything.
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
from nexgen_core.mcp_add import set_server_target  # noqa: E402


def _manifest(sandbox) -> Path:
    return sandbox.mcp_dir / "manifest.yaml"


def _entry(sandbox, name: str) -> dict:
    return load_mcp_manifest(_manifest(sandbox))["servers"][name]


def _mount(sandbox, name: str) -> None:
    """The fixture's servers are inert; these cases are about one that is really mounted."""
    manifest = _manifest(sandbox)
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text.replace(f"  {name}:\n", f"  {name}:\n    enabled: true\n"), encoding="utf-8")


def _backups(sandbox) -> list[Path]:
    return sorted(sandbox.mcp_dir.glob("manifest.yaml.bak-*"))


def test_target_off_removes_only_that_cli(sandbox):
    before = _entry(sandbox, "fake-stdio-tool")
    assert before["targets"] == ["claude", "codex", "antigravity", "opencode"]

    code, message, payload = set_server_target(
        "fake-stdio-tool", "codex", False, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    after = _entry(sandbox, "fake-stdio-tool")
    assert after["targets"] == ["claude", "antigravity", "opencode"]
    assert after["command"] == before["command"]
    assert after["args"] == before["args"]
    assert after["env"] == before["env"]
    assert payload == {
        "name": "fake-stdio-tool",
        "cli": "codex",
        "before": True,
        "after": False,
        "changed": True,
        "needs_sync": True,
        "dry_run": False,
    }
    assert len(_backups(sandbox)) == 1, "the manifest is backed up before it is replaced"


def test_target_on_adds_the_cli(sandbox):
    _mount(sandbox, "fake-codex-only")
    assert _entry(sandbox, "fake-codex-only")["targets"] == ["codex"]

    code, message, payload = set_server_target(
        "fake-codex-only", "opencode", True, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    assert _entry(sandbox, "fake-codex-only")["targets"] == ["codex", "opencode"]
    assert payload["before"] is False
    assert payload["after"] is True
    assert payload["changed"] is True


def test_target_already_in_that_state_writes_nothing(sandbox):
    _mount(sandbox, "fake-stdio-tool")
    before_text = _manifest(sandbox).read_text(encoding="utf-8")

    code, message, payload = set_server_target(
        "fake-stdio-tool", "claude", True, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    assert payload["changed"] is False
    assert payload["needs_sync"] is False
    assert message
    assert _manifest(sandbox).read_text(encoding="utf-8") == before_text
    assert _backups(sandbox) == []


def test_target_off_on_an_entry_without_targets_writes_the_explicit_others(sandbox):
    manifest = _manifest(sandbox)
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + "  fake-no-targets:\n    transport: stdio\n    command: fake-cmd\n",
        encoding="utf-8",
    )

    code, message, payload = set_server_target(
        "fake-no-targets", "codex", False, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    entry = _entry(sandbox, "fake-no-targets")
    assert entry["targets"] == ["claude", "antigravity", "opencode", "openclaw", "dsh"]
    assert entry["command"] == "fake-cmd", "the rest of the entry is untouched"
    assert payload["before"] is True, "an absent targets list means every CLI"


def test_target_dry_run_writes_nothing(sandbox):
    before = sandbox.tree_snapshot()

    code, message, payload = set_server_target(
        "fake-stdio-tool", "codex", False, dry_run=True, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    assert payload["changed"] is True
    assert payload["dry_run"] is True
    assert message
    assert sandbox.tree_snapshot() == before


def test_unknown_server_is_refused_with_a_nonzero_code(sandbox):
    before_text = _manifest(sandbox).read_text(encoding="utf-8")

    code, message, payload = set_server_target(
        "no-such-server", "codex", False, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 2
    assert payload is None
    assert "no-such-server" in message
    assert _manifest(sandbox).read_text(encoding="utf-8") == before_text


def test_unknown_cli_is_refused_with_a_nonzero_code(sandbox):
    code, message, payload = set_server_target(
        "fake-stdio-tool", "not-a-cli", False, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 2
    assert payload is None
    assert "not-a-cli" in message


def test_the_command_is_wired_and_prints_json(sandbox, capsys):
    args = build_parser().parse_args(
        ["mcp", "target", "fake-stdio-tool", "--cli", "codex", "off", "--json"],
    )

    assert args.func(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["name"] == "fake-stdio-tool"
    assert payload["cli"] == "codex"
    assert payload["changed"] is True
    assert "codex" not in _entry(sandbox, "fake-stdio-tool")["targets"]
