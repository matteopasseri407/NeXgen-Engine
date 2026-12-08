"""`nexgen vault unsaved`: the sessions that did real work and never saved it, and closing one.

One job: show the local register to a person or a bot, and take `--done <id>` once what that session
produced is in the Vault. It never reads a session's log and never writes to the Vault itself.
"""
from __future__ import annotations

import sys
from pathlib import Path

from nexgen_core.cli import machine_out
from nexgen_core.i18n import t


def register(vsub) -> None:
    q = vsub.add_parser("unsaved", help=t("List the sessions that did real work and never saved it"))
    q.add_argument("--done", metavar="ID", help=t("Close one session, once what it produced is in the Vault"))
    machine_out.add_write_options(q)
    q.set_defaults(func=cmd_unsaved)


def cmd_unsaved(args) -> int:
    from nexgen_core.paths import resolve_state_dir

    state = resolve_state_dir()
    return _done(args, state, args.done) if args.done else _list(args, state)


def _done(args, state: Path, session_id: str) -> int:
    from nexgen_core.unsaved_sessions import close_session, open_sessions

    dry = bool(args.dry_run)
    found = any(e["id"] == session_id for e in open_sessions(state)) if dry else close_session(state, session_id)
    if not found:
        error = t("There is no open session named '{id}'.", id=session_id)
        remedy = t("List them with 'nexgen vault unsaved', then run the command again.")
        if args.json:
            return machine_out.finish(1, {"changed": False, "dry_run": dry}, error=error, remedy=remedy)
        print(error, remedy, sep="\n", file=sys.stderr)
        return 1
    if args.json:
        return machine_out.finish(0, {"changed": not dry, "dry_run": dry, "closed": session_id})
    print(t("Would close {id}. Nothing was changed.", id=session_id) if dry else t("Closed {id}.", id=session_id))
    return 0


def _list(args, state: Path) -> int:
    from nexgen_core.unsaved_sessions import age_days, open_sessions

    sessions = [
        {**e, "days": age_days(e), "log_present": Path(str(e.get("transcript", ""))).is_file()}
        for e in open_sessions(state)
    ]
    if args.json:
        return machine_out.finish(0, {"changed": False, "dry_run": bool(args.dry_run), "sessions": sessions})
    if not sessions:
        print(t("No session is waiting to be saved."))
        return 0
    print(t("Sessions with work and no save ({count}), oldest first:", count=len(sessions)))
    for e in sessions:
        print(t("  {id}  {date}  {calls} tool calls  {folder}", id=e["id"], date=str(e.get("since", ""))[:10],
                calls=e.get("calls", "?"), folder=e.get("cwd", "")))
        if not e.get("transcript"):
            print(t("    log: kept by {cli} itself, session {session}", cli=e.get("cli", "?"), session=e.get("session", "?")))
            continue
        line = "    log: {path}" if e["log_present"] else "    log: {path} (no longer there)"
        print(t(line, path=e["transcript"]))
    print(t("After writing to the Vault what one produced, close it: nexgen vault unsaved --done <id>"))
    return 0
