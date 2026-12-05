"""Command line for the optional local lane: dispatcher only.

Two domains survive the retirement of the lane's own model loop, and each
lives in nexgen_local.cmds: `drive` (stage, upload, MCP server) and `sup`
(the supervised task folders). This module keeps argument wiring (main) and
re-exports every cmd_* so `from nexgen_local import cli` and
`cli.cmd_drive_propose` keep working.
"""
from __future__ import annotations

import argparse

from nexgen_core.console import use_utf8

from .cmds import base as _base
from .cmds.drive import cmd_drive_mcp, cmd_drive_propose, cmd_drive_upload
from .cmds.sup import (
    cmd_sup_attach, cmd_sup_costi, cmd_sup_start, cmd_sup_status, cmd_sup_window_check, register_sup,
)


def _version() -> str:
    return _base.version_str()


_config = _base.get_config


__all__ = [
    "cmd_drive_propose", "cmd_drive_upload", "cmd_drive_mcp", "main",
    "cmd_sup_start", "cmd_sup_status", "cmd_sup_attach", "cmd_sup_costi", "cmd_sup_window_check",
]


def _utf8_console() -> None:
    """Make the lane's own output UTF-8, whatever code page the console started with.

    The `sup` verbs print `·`, `unità` and `integrità`; on a Windows console whose
    code page is not UTF-8 those characters reached the reader as `?` or as a
    replacement box, and the same bytes are what a captured run shows. The rule
    itself is `nexgen_core.console`'s, because `nexgen` needs the same one for the
    line a hook decodes; this name is what every verb of this lane calls.
    """
    use_utf8()


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    parser = argparse.ArgumentParser(
        prog="nexgen-local",
        description="Lane locale governata: sola lettura, tool decisi dal motore, ricevute su audit.",
    )
    parser.add_argument("--version", action="version", version=f"nexgen-local {_version()}")
    sub = parser.add_subparsers(dest="command", required=True)

    drive_propose = sub.add_parser("drive-propose", help="prepara un caricamento su Drive (dentro vault/repo)")
    drive_propose.add_argument("--file", required=True, help="file locale da caricare")
    drive_propose.add_argument("--name", default="", help="nome su Drive (default: nome file)")
    drive_propose.add_argument("--folder", default="", help="id cartella di destinazione")
    drive_propose.add_argument("--json", action="store_true")
    drive_propose.set_defaults(func=cmd_drive_propose)

    drive_upload = sub.add_parser("drive-upload", help="carica una proposta approvata (serve --yes)")
    drive_upload.add_argument("proposal_id")
    drive_upload.add_argument("--yes", action="store_true")
    drive_upload.add_argument("--json", action="store_true")
    drive_upload.set_defaults(func=cmd_drive_upload)

    drive_mcp = sub.add_parser("drive-mcp", help="server MCP stdio: Drive per tutti gli agenti")
    drive_mcp.add_argument("--vault")
    drive_mcp.add_argument("--repo", action="append")
    drive_mcp.add_argument("--audit")
    drive_mcp.set_defaults(func=cmd_drive_mcp)

    register_sup(sub)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
