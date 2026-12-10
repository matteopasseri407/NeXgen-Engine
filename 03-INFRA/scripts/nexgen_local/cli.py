"""Command line for the optional local lane: dispatcher only.

One domain survives the retirement of the lane's own model loop and of local
supervision (which Orca now runs): `drive` (stage, upload, MCP server), in nexgen_local.cmds. This
module keeps argument wiring (main) and re-exports every cmd_* so
`from nexgen_local import cli` and `cli.cmd_drive_propose` keep working.
"""
from __future__ import annotations

import argparse
import sys

from nexgen_core.console import use_utf8
from nexgen_core.i18n import t

from .cmds import base as _base
from .cmds import declare as _declare
from .cmds import gate as _gate
from .cmds.drive import cmd_drive_mcp, cmd_drive_propose, cmd_drive_upload
from .cmds.models import cmd_status, cmd_stop, cmd_use


def _version() -> str:
    return _base.version_str()


_config = _base.get_config


__all__ = ["cmd_drive_propose", "cmd_drive_upload", "cmd_drive_mcp", "cmd_status", "cmd_use", "cmd_stop", "main"]


def _utf8_console() -> None:
    """Make the lane's own output UTF-8, whatever code page the console started with.

    The verbs print Italian text; on a Windows console whose code page is not UTF-8
    those characters reached the reader as `?` or as a replacement box, and the
    same bytes are what a captured run shows. The rule itself is `nexgen_core.console`'s,
    because `nexgen` needs the same one for the line a hook decodes; this name is what every verb of this lane calls.
    """
    use_utf8()


def build_parser() -> argparse.ArgumentParser:
    """The lane's parser: the verbs, their options and their handlers."""
    parser = argparse.ArgumentParser(
        prog="nexgen-local",
        description=t("Governed local lane: read-only, tools chosen by the engine, receipts on the audit log."),
    )
    parser.add_argument("--version", action="version", version=f"nexgen-local {_version()}")
    sub = parser.add_subparsers(dest="command", required=True)

    drive_propose = sub.add_parser("drive-propose", help=t("prepare an upload to Drive (inside the vault or the repos)"))
    drive_propose.add_argument("--file", required=True, help=t("local file to upload"))
    drive_propose.add_argument("--name", default="", help=t("name on Drive (default: the file name)"))
    drive_propose.add_argument("--folder", default="", help=t("destination folder id"))
    drive_propose.add_argument("--json", action="store_true")
    drive_propose.set_defaults(func=cmd_drive_propose)

    drive_upload = sub.add_parser("drive-upload", help=t("upload an approved proposal (needs --yes)"))
    drive_upload.add_argument("proposal_id")
    drive_upload.add_argument("--yes", action="store_true")
    drive_upload.add_argument("--json", action="store_true")
    drive_upload.set_defaults(func=cmd_drive_upload)

    drive_mcp = sub.add_parser("drive-mcp", help=t("stdio MCP server: Drive for every agent"))
    drive_mcp.add_argument("--vault")
    drive_mcp.add_argument("--repo", action="append")
    drive_mcp.add_argument("--audit")
    drive_mcp.set_defaults(func=cmd_drive_mcp)

    status = sub.add_parser("status", help=t("show which declared local model answers and which is in use (read-only)"))
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=cmd_status)

    use = sub.add_parser("use", help=t("make one local model the one this machine runs (starts it, refuses if another is in use)"))
    use.add_argument("model")
    use.add_argument("--minutes", type=int, default=15, help=t("how long the model stays marked in use (default 15)"))
    use.add_argument("--force", action="store_true", help=t("take the machine even if another model is in use"))
    use.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Show what would change, write nothing"))
    use.add_argument("--json", action="store_true")
    use.set_defaults(func=cmd_use)

    stop = sub.add_parser("stop", help=t("stop the local model that answers and free the use"))
    stop.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Show what would change, write nothing"))
    stop.add_argument("--json", action="store_true")
    stop.set_defaults(func=cmd_stop)
    _declare.register(sub)
    _gate.register(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    parser = build_parser()
    if not (sys.argv[1:] if argv is None else argv):
        # Like every other group: no verb prints the page that lists them instead of an error.
        parser.print_help()
        return 0
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
