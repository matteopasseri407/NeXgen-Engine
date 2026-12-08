"""`nexgen mcp exposure`: move a declared server between the gateway and a direct mount, in the manifest only.

Before this, `--eager` existed only while adding a server: one already declared could be moved only by editing
YAML by hand. The command changes `exposure` (and the older `lazy` flag, so an older engine reads the same),
never gives a server to a CLI that did not have it, and refuses to put the gateway or the Vault behind the gateway.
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
from nexgen_core.mcp_exposure import set_server_exposure  # noqa: E402
from nexgen_core.mcp_placement import CLIS, place  # noqa: E402

MANIFEST = """schema_version: 1
servers:
  # the gateway
  lazy-mcp:
    exposure: eager
    command: python3
    args: ["lazy-mcp.py"]
    targets: [claude, codex]
  vault-library:
    exposure: eager
    url: "https://example.invalid/mcp"
    targets: [claude, codex]

  # tickets, behind the gateway
  tickets:
    exposure: lazy
    lazy: true
    command: npx
    targets: [claude, codex]

  old-style:
    lazy: true
    lazy_targets: [codex]
    command: npx
    targets: [claude, codex]

  off-everywhere:
    exposure: lazy
    enabled: false
    command: npx
    targets: [claude]

  signs-in:
    exposure: eager
    url: "https://example.invalid/oauth"
    oauth: true
    targets: [claude]

  elsewhere:
    exposure: eager
    command: npx
    targets: [opencode]
"""


def _manifest(sandbox) -> Path:
    path = sandbox.mcp_dir / "manifest.yaml"
    if "vault-library" not in path.read_text(encoding="utf-8"):
        path.write_text(MANIFEST, encoding="utf-8")
    return path


def _run(sandbox, name: str, exposure: str, **kwargs):
    _manifest(sandbox)
    return set_server_exposure(name, exposure, home=sandbox.home, vault_data=sandbox.vault, **kwargs)


def _entry(sandbox, name: str) -> dict:
    return load_mcp_manifest(_manifest(sandbox))["servers"][name]


def _backups(sandbox) -> list[Path]:
    return sorted(sandbox.mcp_dir.glob("manifest.yaml.bak-*"))


def _placements(sandbox, name: str) -> dict:
    entry = _entry(sandbox, name)
    return {cli: place(entry, cli).kind for cli in CLIS if place(entry, cli).kind != "absent"}


def test_eager_mounts_it_directly_and_says_what_that_costs(sandbox):
    code, message, payload = _run(sandbox, "tickets", "eager")

    assert code == 0, message
    assert _placements(sandbox, "tickets") == {"claude": "direct", "codex": "direct"}
    assert _entry(sandbox, "tickets")["lazy"] is False
    assert "every session" in message and "claude, codex" in message
    assert payload == {"name": "tickets", "before": "lazy", "after": "eager", "clis": ["claude", "codex"],
                       "changed": True, "needs_sync": True, "dry_run": False}
    assert len(_backups(sandbox)) == 1
    assert "# tickets, behind the gateway" in _manifest(sandbox).read_text(encoding="utf-8")


def test_lazy_puts_it_back_behind_the_gateway(sandbox):
    _run(sandbox, "tickets", "eager")

    code, message, _ = _run(sandbox, "tickets", "lazy")

    assert code == 0, message
    assert _placements(sandbox, "tickets") == {"claude": "gateway", "codex": "gateway"}
    assert _entry(sandbox, "tickets")["lazy"] is True


def test_a_dry_run_writes_nothing_and_still_warns(sandbox):
    before = _manifest(sandbox).read_text(encoding="utf-8")

    code, message, payload = _run(sandbox, "tickets", "eager", dry_run=True)

    assert code == 0 and payload["dry_run"] is True and payload["changed"] is True
    assert "every session" in message
    assert _manifest(sandbox).read_text(encoding="utf-8") == before and _backups(sandbox) == []


def test_already_there_writes_nothing(sandbox):
    code, _, payload = _run(sandbox, "tickets", "lazy")

    assert code == 0 and payload["changed"] is False and _backups(sandbox) == []


def test_the_vault_and_the_gateway_never_go_behind_the_gateway(sandbox):
    for name in ("vault-library", "lazy-mcp"):
        before = _manifest(sandbox).read_text(encoding="utf-8")

        code, message, payload = _run(sandbox, name, "lazy")

        assert code != 0 and payload is None and name in message
        assert _manifest(sandbox).read_text(encoding="utf-8") == before


def test_a_server_that_is_off_is_not_switched_on_by_the_move(sandbox):
    code, message, payload = _run(sandbox, "off-everywhere", "eager")

    assert code != 0 and payload is None and "mcp target" in message


def test_a_move_that_would_break_the_plan_is_refused(sandbox):
    for name in ("signs-in", "elsewhere"):  # OAuth cannot pass the gateway; opencode has no gateway here
        code, message, payload = _run(sandbox, name, "lazy")

        assert code != 0 and payload is None, name
        assert name in message


def test_an_older_entry_gives_no_cli_more_or_less_than_it_had(sandbox):
    assert _placements(sandbox, "old-style") == {"codex": "gateway"}

    code, message, payload = _run(sandbox, "old-style", "eager")

    assert code == 0, message
    assert _placements(sandbox, "old-style") == {"codex": "direct"}
    assert payload["clis"] == ["codex"]


def test_an_unknown_name_is_an_error(sandbox):
    code, message, payload = _run(sandbox, "nope", "eager")

    assert code != 0 and payload is None and "nope" in message


def test_the_command_previews_as_one_json_object(sandbox, capsys):
    before = _manifest(sandbox).read_text(encoding="utf-8")
    args = build_parser().parse_args(["mcp", "exposure", "tickets", "eager", "--dry-run", "--json"])

    assert args.func(args) == 0

    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["after"] == "eager" and out["applied"] is False and out["dry_run"] is True
    assert _manifest(sandbox).read_text(encoding="utf-8") == before


def test_a_refusal_in_json_carries_the_reason_and_a_remedy(sandbox, capsys):
    _manifest(sandbox)
    args = build_parser().parse_args(["mcp", "exposure", "vault-library", "lazy", "--json"])

    assert args.func(args) != 0

    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and "vault-library" in out["error"] and out["remedy"]
