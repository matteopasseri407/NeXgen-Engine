"""The old `secret set-host` verb previews like every command that writes: nothing is asked, nothing is stored."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.cli import build_parser, secret_legacy_cmds  # noqa: E402 - sys.path shim


def test_set_host_dry_run_reaches_the_writer_as_a_preview_for_this_machine(monkeypatch) -> None:
    seen = {}
    monkeypatch.setattr(secret_legacy_cmds, "cmd_secret_set", lambda args: seen.update(vars(args)) or 0)

    args = build_parser().parse_args(["secret", "set-host", "MY_KEY", "--dry-run"])

    assert args.func(args) == 0
    assert (seen["name"], seen["dry_run"], seen["this_host"]) == ("MY_KEY", True, True)
