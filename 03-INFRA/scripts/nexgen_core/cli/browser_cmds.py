"""`nexgen browser mode`: say or change which browser the agent drives on this computer.

One job: read the machine's browser mode, or record a new one and align the connector files at once.
"""
from __future__ import annotations

from nexgen_core import apply_change, browser_mode
from nexgen_core.cli import machine_out, switch
from nexgen_core.i18n import t


def _current() -> dict:
    """What this machine runs now, and the profile it keeps when it keeps one."""
    choice = browser_mode.recorded() or {}
    persistent = bool(choice.get("persistent"))
    return {"mode": browser_mode.mode(), "recorded": bool(choice), "persistent": persistent,
            **({"profile": str(browser_mode.profile_dir())} if persistent else {})}


def _show(args) -> int:
    """Print the current mode; nothing is written."""
    state = _current()
    if getattr(args, "json", False):
        machine_out.emit({"ok": True, "changed": False, **state})
        return 0
    print(t("Browser mode on this computer: {mode}", mode=state["mode"]))
    if state["persistent"]:
        print(t("It keeps its sign-ins in {path}", path=state["profile"]))
    return 0


def _refusal(args, server: dict | None) -> tuple[str, str] | None:
    """Why this change cannot be made, with the remedy, or None."""
    if args.persistent and args.mode != "headless":
        return t("'--persistent' only applies to the headless browser."), "nexgen browser mode headless --persistent"
    if args.mode == "headless" and not browser_mode.runs_extension(server):
        return (t("The MCP manifest has no 'playwright' server with '--extension' to turn headless."),
                t("Restore the engine's 'playwright' entry in the MCP manifest, then run the command again."))
    return None


def _change(args) -> int:
    """Record the mode (unless `--dry-run`) and align every connector file."""
    from nexgen_core.paths import resolve_vault_data

    server = browser_mode.declared_server(resolve_vault_data())
    refused = _refusal(args, server)
    if refused:
        return switch.settle(args, 2, refused[0], None, dict, what="", error_remedy=refused[1])
    before = browser_mode.recorded()
    wanted = {"mode": args.mode, **({"persistent": True} if args.persistent else {})}
    dry_run = args.dry_run
    if not dry_run and before != wanted:
        browser_mode.record(args.mode, persistent=args.persistent)
    payload = {"changed": before != wanted and not dry_run, "dry_run": dry_run, "mode": args.mode,
               "previous": (before or {}).get("mode", "extension"), "persistent": args.persistent}
    message = (t("Would set the browser mode to {mode}.", mode=args.mode) if dry_run
               else t("Browser mode on this computer: {mode}", mode=args.mode))
    if args.mode == "headless":
        payload["download"] = browser_mode.install_command(server)
        message += "\n" + t("Download the browser once: {command}", command=payload["download"])
    if args.persistent:
        payload["profile"] = str(browser_mode.profile_dir())
        message += "\n" + t("Whoever can use the agent or read {path} can act with the sign-ins kept there.",
                            path=payload["profile"])
    return switch.settle(args, 0, message, payload, lambda: apply_change.align_mcp(None),
                         what=t("the connectors of every assistant"), error_remedy="")


def cmd_browser_mode(args) -> int:
    """Without a mode, say it; with one, change it."""
    if getattr(args, "mode", None) is None and not getattr(args, "persistent", False):
        return _show(args)
    return _change(args)


def register(sub) -> None:
    p = sub.add_parser("browser", help=t("Which browser the agent drives on this computer"))
    p.set_defaults(func=cmd_browser_mode)
    q = p.add_subparsers(dest="browser_command", metavar="browser").add_parser(
        "mode", help=t("Say or change the browser mode of this computer"))
    q.add_argument("mode", nargs="?", choices=list(browser_mode.MODES),
                   help=t("extension (your Chrome), headless (no screen, no accounts of yours) or off"))
    q.add_argument("--persistent", action="store_true",
                   help=t("With headless: keep the sign-ins in a profile folder on this computer"))
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_browser_mode)
