"""Whether a provider's plan still has room, as `orca account list --json` says.

nexgen: one-job reason="answer one yes or no for an automation's precheck from Orca's public account list, with no model"
One job: read the session, week and month windows of one provider and nothing else. The engine keeps no
cache, asks no provider and reads no credential: when Orca cannot say, the answer is "unknown" and the
caller decides which side is safe.
"""
from __future__ import annotations

import json
import subprocess

from nexgen_core.processes import no_window_kwargs

WINDOWS = ("session", "weekly", "monthly")
BELOW = 95.0
#: Orca refreshes a stale reading before it answers; Orca's own precheck limit is 60 seconds.
TIMEOUT_SECONDS = 45
#: Where Orca files the reading of an agent whose id is not the key it uses.
_KEYS = {"opencode": "opencodeGo", "opencode-go": "opencodeGo"}


def windows(binary: str | None, provider: str) -> dict[str, float] | None:
    """Percent used per known window of this provider, or None when Orca cannot say."""
    if not binary:
        return None
    try:
        done = subprocess.run([binary, "account", "list", "--json"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=TIMEOUT_SECONDS,
                              stdin=subprocess.DEVNULL, check=False, **no_window_kwargs())
        data = json.loads(done.stdout or "") if done.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):  # nexgen: allow reason="no usable reply is the answer 'unknown'"
        return None
    name = provider.strip().lower()
    try:
        entry = data["result"]["rateLimits"][_KEYS.get(name, name)]
        found = {window: (entry.get(window) or {}).get("usedPercent") for window in WINDOWS}
    except (KeyError, TypeError, AttributeError):  # nexgen: allow reason="a provider Orca does not list is 'unknown'"
        return None
    known = {window: float(used) for window, used in found.items() if isinstance(used, (int, float))}
    return known or None


def has_room(used: dict[str, float], below: float = BELOW) -> bool:
    return all(percent < below for percent in used.values())
