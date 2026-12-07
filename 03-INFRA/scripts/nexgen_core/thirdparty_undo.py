"""`nexgen skills update --undo NAME`: take one item back to the version it had before the last update.

One job: read what the state file remembers about the last update of an item, move its pin back with the
same machinery that moved it forward (locks, copies, doctor photograph, commit), and remember that this
version was backed away from, so the next hourly beat does not apply it again.
"""
from __future__ import annotations

import time
from pathlib import Path

from nexgen_core import thirdparty_summary as summary
from nexgen_core.i18n import t
from nexgen_core.thirdparty_update import _apply, _note_for, announce, machine_for


def _remembered(runs: list, kind: str, name: str) -> dict | None:
    """The most recent update of this item the state file recorded, newest first."""
    for run in reversed(runs):
        for entry in reversed(run.get("updated") or []):
            if entry.get("name") == name and entry.get("kind") == kind:
                return entry
    return None


def run_undo(*, scope: str, names: tuple[str, ...], home: Path | None = None, vault_data: Path | None = None,
             state_dir: Path | None = None, sync: bool = True, verify=None, snapshot=None, publish=None,
             now: float | None = None) -> dict:
    """Moves each named item back; returns the usual summary with `undo: true` on what went back."""
    now = time.time() if now is None else now
    machine = machine_for(home, vault_data, state_dir, sync=sync, verify=verify, snapshot=snapshot, publish=publish)
    state = summary.read_state(machine.state)
    items = []
    for name in names:
        entry = _remembered(state["runs"], scope, name)
        if entry is None or not isinstance(entry.get("target"), dict):
            raise ValueError(t("No update of '{name}' is recorded on this machine, so there is nothing to undo.", name=name))
        label = "MCP server" if scope == "mcp" else "skill"
        items.append({"what": f"{label} '{name}'", "pinned": entry["to"], "upstream": entry["from"],
                      "target": entry["target"]})
    run = summary.empty(now)
    moved, notes = _apply(machine, items)
    moved_whats = {i["what"] for i in moved}
    held = list(state["held_back"])
    for item in items:
        name = item["what"].split("'")[1]
        if item["what"] in moved_whats:
            run["updated"].append({"name": name, "kind": scope, "from": item["pinned"], "to": item["upstream"],
                                   "target": item["target"], "undo": True})
            held.append({"name": name, "kind": scope, "version": item["pinned"],
                         "reason": t("undone by a person"), "at": now})
        else:
            run["notes"].append(f"{name}: {_note_for(item, notes)}")
    run["ok"] = len(run["updated"]) == len(items)
    announce(machine, run)
    summary.record(machine.state, run, held_back=held)
    return run
