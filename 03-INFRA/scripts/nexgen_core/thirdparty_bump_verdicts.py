"""Reading the verdict file the hourly beat leaves behind, and recomputing it when it is stale.

One job: find the guardian's verdicts for a bump. `thirdparty_bump` re-exports every name here, so the
beat, the commands and the tests keep importing them from where they always did.
"""
from __future__ import annotations

import time
from pathlib import Path

from nexgen_core.paths import resolve_engine_root

GUARD_FILE_NAME = "third-party-guard.json"
GUARD_FRESH_HOURS = 24


def _guard_file(state_dir: Path) -> Path:
    return Path(state_dir) / "nexgen" / GUARD_FILE_NAME


def _read_guard(state_dir: Path) -> dict | None:
    import json

    try:
        data = json.loads(_guard_file(state_dir).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):  # nexgen: allow reason="no readable verdict file is the answer 'none yet'; the caller recomputes"
        return None


def _guard_fresh(payload: dict | None) -> bool:
    if not payload:
        return False
    try:
        age_hours = (time.time() - float(payload.get("checked_at", 0))) / 3600
    except (TypeError, ValueError):  # nexgen: allow reason="a verdict file with no usable time is simply not fresh"
        return False
    return age_hours < GUARD_FRESH_HOURS


def read_guard_payload(state_dir: Path) -> dict | None:
    """The verdict file the hourly beat leaves behind, if any."""
    return _read_guard(Path(state_dir))


def refresh_verdicts(home: Path, vault_data: Path, state_dir: Path) -> dict | None:
    """Recomputes depwatch findings plus guardian verdicts, synchronously.

    Only used when the hourly beat hasn't left fresh verdicts: the human
    invoked this command, so waiting on bounded network checks is their
    choice, not a background surprise.
    """
    from nexgen_core.beat import Heartbeat

    beat = Heartbeat(state_dir=state_dir, vault_data=vault_data,
                     engine_root=resolve_engine_root(home))
    watch = beat.run_dependency_watch()
    if not watch.get("ok"):
        return None
    return _read_guard(state_dir)
