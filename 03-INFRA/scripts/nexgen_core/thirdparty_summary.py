"""The one summary every third-party update run leaves behind.

One job: give `nexgen skills update`, `nexgen mcp update` and the hourly beat the same account of what
they did (what moved, what waits for a person, what the publisher withdrew, what was put back), say it
the same way on a terminal and in JSON, and keep the last runs that changed something in one state file
the doctor and `nexgen info` read. It decides nothing and applies nothing.

The state file is written only when the news is new: a quiet hourly beat must not rewrite it, or "when
did something last change" would read as "a minute ago" forever.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.marks import safe_text
from nexgen_core.thirdparty_status import _short

STATE_FILE_NAME = "third-party-last-update.json"
#: How many runs that changed something the file remembers.
KEEP_RUNS = 10


def state_path(state_dir: Path) -> Path:
    return Path(state_dir) / "nexgen" / STATE_FILE_NAME


def empty(now: float | None = None) -> dict:
    """A summary with nothing in it: the shape a bot can rely on, whatever happened."""
    return {"ok": True, "checked_at": time.time() if now is None else now, "updated": [], "waiting": [],
            "retired": [], "unchanged": 0, "rolled_back": [], "published": False, "notes": []}


def read_state(state_dir: Path) -> dict:
    """{"last", "runs", "held_back"} as saved; anything unreadable reads as never having run."""
    blank: dict = {"last": None, "runs": [], "held_back": []}
    try:
        data = json.loads(state_path(state_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return blank
    if not isinstance(data, dict):
        return blank
    last = data.get("last")
    runs, held = data.get("runs"), data.get("held_back")
    return {"last": last if isinstance(last, dict) else None,
            "runs": runs if isinstance(runs, list) else [],
            "held_back": held if isinstance(held, list) else []}


def is_held_back(held_back: list, name: str, version: str) -> bool:
    """True when this exact version of this item was put back (or undone) and nobody approved it since."""
    return any(isinstance(h, dict) and h.get("name") == name and h.get("version") == version
               for h in held_back)


def _waiting_key(run: dict | None) -> list:
    return sorted((str(w.get("name")), str(w.get("to"))) for w in (run or {}).get("waiting") or [])


def record(state_dir: Path, run: dict, held_back: list | None = None) -> bool:
    """Saves the run when it is news; returns whether the file was written.

    News is: something moved, something was put back, the list of waiting items differs from the last one
    saved, or the held-back list changed. `runs` keeps only the runs that moved or put something back.
    """
    saved = read_state(state_dir)
    moved = bool(run["updated"] or run["rolled_back"])
    waiting_changed = _waiting_key(run) != _waiting_key(saved["last"])
    held_changed = held_back is not None and held_back != saved["held_back"]
    if not (moved or waiting_changed or held_changed):
        return False
    runs = saved["runs"] + [run] if moved else saved["runs"]
    payload = {"last": run, "runs": runs[-KEEP_RUNS:],
               "held_back": saved["held_back"] if held_back is None else held_back}
    path = state_path(state_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(payload, indent=2) + "\n")
    return True


def _when(checked_at: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(checked_at))


def render(run: dict) -> str:
    """The summary in a few plain lines: nothing for an empty section, one line per item."""
    lines = [t("Third-party update, checked {when}", when=_when(run["checked_at"]))]
    if run["updated"]:
        lines.append(t("Updated ({count}):", count=len(run["updated"])))
        lines += [f"  {u['name']} ({u['kind']})  {_short(str(u['from']))} -> {_short(str(u['to']))}"
                  for u in run["updated"]]
    if run["waiting"]:
        lines.append(t("Waiting for a person ({count}):", count=len(run["waiting"])))
        lines += [f"  {w['name']}  {_short(str(w['from']))} -> {_short(str(w['to']))}: {w['reason']}  [{w['command']}]"
                  for w in run["waiting"]]
    if run["retired"]:
        lines.append(t("Withdrawn by the publisher ({count}):", count=len(run["retired"])))
        lines += [f"  {r['name']} {r['version']}: {r['todo']}" for r in run["retired"]]
    if run["rolled_back"]:
        lines.append(t("Put back ({count}):", count=len(run["rolled_back"])))
        lines += [f"  {r['name']}: {r['reason']}" for r in run["rolled_back"]]
    if run["unchanged"]:
        lines.append(t("Unchanged: {count}", count=run["unchanged"]))
    if run["updated"]:
        lines.append(t("Published to the other machines: yes") if run["published"]
                     else t("Published to the other machines: no"))
    lines += [f"  {note}" for note in run["notes"]]
    if len(lines) == 1:
        lines.append(t("Nothing to update."))
    return safe_text("\n".join(lines))


def exit_code(run: dict) -> int:
    """0 when the run did what it was asked, 1 when something failed or was put back."""
    return 0 if run["ok"] and not run["rolled_back"] else 1
