"""`nexgen memory status`: the form of the memory here, what is missing, and a real start of it.

One job: print `memory.status` and, for the minimal form, start the notes server once as an
assistant would, list its tools and stop it. Writes nothing.
"""
from __future__ import annotations

import os

from nexgen_core.cli import machine_out
from nexgen_core.i18n import t
from nexgen_core.memory import local, record, status
from nexgen_core.paths import resolve_engine_root, resolve_vault_data

PROBE_SECONDS = 60.0


def register(sub) -> None:
    p = sub.add_parser("memory", help=t("The memory of this computer: its form and whether it answers"))
    verbs = p.add_subparsers(dest="memory_command", metavar="verb")
    q = verbs.add_parser("status", help=t("The form of the memory, what is missing, and a real start of it"))
    q.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    q.set_defaults(func=cmd_status)
    p.set_defaults(func=lambda a: p.print_help() or 0)


def probe(vault, engine) -> tuple[bool, str]:
    """Starts the local notes server, asks for its tools, stops it."""
    from nexgen_core.mcp_stdio import StdioSession

    script = engine / "scripts" / "nexgen_core" / "memory" / "serve.py"
    session = StdioSession([local.interpreter(), str(script), "--vault", str(vault)], env=dict(os.environ))
    try:
        listed = session.call("tools/list", {}, PROBE_SECONDS)
    except Exception as exc:  # noqa: BLE001 - whatever stops the start is the answer of a status command
        return False, t("The memory did not start: {error}", error=exc)
    finally:
        session.close()
    return True, t("The memory starts and offers {count} tools.", count=len(listed.get("tools", [])))


def cmd_status(args) -> int:
    vault, engine = resolve_vault_data(), resolve_engine_root()
    found = status.read(vault, engine)
    payload = {"ok": True, "changed": False, **found.as_dict(), "message": found.line()}
    starts, said = (None, "")
    if found.memory.form == record.MINIMAL:
        starts, said = probe(vault, engine)
        payload.update(starts=starts, probe=said)
    code = 0 if starts is not False else 1
    if args.json:
        if code:
            payload.update(ok=False, error=said, remedy=t("Run 'nexgen doctor', then try again."))
        machine_out.emit(payload)
    else:
        print(found.line())
        if said:
            print(said)
    return code
