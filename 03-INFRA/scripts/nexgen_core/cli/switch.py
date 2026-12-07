"""What `mcp target`, `skills target`, `mcp remove` and `mcp add` say and do after the manifest edit.

One job: take the answer of the manifest edit, align what it touched (unless `--dry-run`, `--no-sync` or
nothing changed), and print one JSON object or two plain lines. The JSON keeps `changed` and `needs_sync`
(Orca's panel reads them: `needs_sync` is false after a successful alignment) and gains `applied`, with the
`reason` and the `remedy` when it is false. An edit that failed prints `error` and `remedy` and a non-zero code.
"""
from __future__ import annotations

import sys
from collections.abc import Callable

from nexgen_core import apply_change
from nexgen_core.cli import machine_out
from nexgen_core.i18n import t


def add_no_sync(parser) -> None:
    """The option that lets a person make several edits and align once."""
    parser.add_argument("--no-sync", dest="no_sync", action="store_true",
                        help=t("Change the manifest only; align later with 'nexgen sync'"))


def _repeated_keys() -> list[str]:
    from nexgen_core.checks.manifest_duplicates import duplicate_notes
    from nexgen_core.paths import resolve_vault_data

    return duplicate_notes(resolve_vault_data())


def settle(args, code: int, message: str, payload: dict | None, align: Callable[[], dict], *,
           what: str, error_remedy: str) -> int:
    """Print the result of one manifest edit, aligning it first when that is due."""
    as_json = getattr(args, "json", False)
    if code != 0 or payload is None:
        if as_json:
            machine_out.emit(machine_out.failure(message, error_remedy))
        else:
            print(message, file=sys.stderr)
            print(error_remedy, file=sys.stderr)
        return code or 1
    if payload.get("dry_run"):
        outcome = apply_change.skipped(t("dry run"), needs_sync=False)
    elif not payload.get("changed"):
        outcome = apply_change.skipped(t("nothing changed"), needs_sync=False)
    elif getattr(args, "no_sync", False):
        outcome = apply_change.skipped("--no-sync", needs_sync=True)
    else:
        outcome = align()
    payload.update(outcome)
    # A manifest written by hand can repeat a key (the last one wins): the edit keeps it, and says so.
    notes = _repeated_keys()
    if notes:
        payload["warnings"] = notes
    if as_json:
        machine_out.emit({"ok": True, **payload})
        return 0
    print(message)
    for note in notes:
        print(f"  ! {note}")
    extra = apply_change.sentence(outcome, what=what) or (
        t("Run 'nexgen sync' when you are done to align it.") if outcome.get("needs_sync") else "")
    if extra:
        print(extra)
    return 0
