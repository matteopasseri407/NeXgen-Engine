"""The register of sessions that did real work and never saved it: read it, and close an entry.

One job: the Python side of the files the save reminder writes (`hooks/nexgen-save-ledger.mjs`), one
JSON file per session under `<state>/unsaved-sessions/`. An entry holds no content of the session, only
where its log is, so a bot can read that and write to the Vault what is missing.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from nexgen_core.files import atomic_write_text

FOLDER = "unsaved-sessions"


def _entry(path: Path) -> dict | None:
    """One open entry, or None for a closed one and for a file that is not an entry."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="a half-written entry is rewritten by the next end of turn; listing the others matters more"
        return None
    if not isinstance(data, dict) or data.get("closed") or data.get("id") != path.stem:
        return None
    return data


def open_sessions(state_dir: Path) -> list[dict]:
    """Every session still waiting, the oldest first."""
    folder = state_dir / FOLDER
    entries = [entry for path in folder.glob("*.json") if (entry := _entry(path))] if folder.is_dir() else []
    return sorted(entries, key=lambda e: str(e.get("since", "")))


def age_days(entry: dict, now: datetime | None = None) -> int:
    """Whole days since the session was first noted; 0 when its date cannot be read."""
    try:
        since = datetime.fromisoformat(str(entry.get("since", "")).replace("Z", "+00:00"))
        return max(0, ((now or datetime.now(timezone.utc)) - since).days)
    except (ValueError, TypeError):  # nexgen: allow reason="an unreadable date only loses the age; the entry is still listed"
        return 0


def close_session(state_dir: Path, session_id: str) -> bool:
    """Mark one open entry as distilled; False when no open entry has that id."""
    entry = next((e for e in open_sessions(state_dir) if e["id"] == session_id), None)
    if entry is None:
        return False
    closed = {**entry, "closed": datetime.now(timezone.utc).isoformat()}
    atomic_write_text(state_dir / FOLDER / f"{session_id}.json", json.dumps(closed, indent=2) + "\n")
    return True
