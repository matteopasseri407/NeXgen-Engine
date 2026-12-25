"""Whether a provider's plan still has room, as `orca account list --json` says.

nexgen: one-job reason="answer one yes or no for an automation's precheck from Orca's public account list, with no model"
One job: read the session, week and month windows of one provider and nothing else. The engine keeps no
cache, asks no provider and reads no credential: when Orca cannot say, the answer is "unknown" and the
caller decides which side is safe. A name Orca's list does not hold is not "unknown" but a mistake.
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone

from nexgen_core.processes import no_window_kwargs

WINDOWS = ("session", "weekly", "monthly")
BELOW = 95.0
#: Orca refreshes a stale reading before it answers; Orca's own precheck limit is 60 seconds.
TIMEOUT_SECONDS = 45
#: Where Orca files the reading of an agent whose id is not the key it uses.
_AGENTS = {"opencode": "opencodeGo", "opencode2": "opencodeGo"}
#: How a key of Orca's list is shown to a person when it is not spelled as the agent is.
_SHOWN = {"opencodeGo": ("opencode", "opencode-go")}


class UnknownProvider(ValueError):
    """A name that matches nothing in Orca's list; `valid` holds the names that do."""

    def __init__(self, valid: list[str]) -> None:
        super().__init__(", ".join(valid))
        self.valid = valid


def _plain(name: str) -> str:
    return name.strip().casefold().replace("-", "").replace("_", "")


def _key(limits: dict, provider: str) -> str | None:
    """Orca's key for this name; None when Orca lists no plan at all. `limits` also carries flags and targets."""
    plans = [key for key, value in limits.items()
             if (value is None or isinstance(value, dict)) and not key.endswith("Target")]
    if not plans:
        return None
    name = _plain(provider)
    wanted = _plain(_AGENTS.get(name, name))
    found = next((key for key in plans if _plain(key) == wanted), None)
    if found is None:
        raise UnknownProvider(sorted(shown for key in plans for shown in _SHOWN.get(key, (key,))))
    return found


def account_limits(binary: str | None) -> dict | None:
    """Orca's list of plans as it prints it, or None when Orca cannot say."""
    if not binary:
        return None
    try:
        done = subprocess.run([binary, "account", "list", "--json"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=TIMEOUT_SECONDS,
                              stdin=subprocess.DEVNULL, check=False, **no_window_kwargs())
        limits = json.loads(done.stdout or "")["result"]["rateLimits"] if done.returncode == 0 else None
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):  # nexgen: allow reason="no usable reply is the answer 'unknown'"
        return None
    return limits if isinstance(limits, dict) else None


def shown_name(key: str) -> str:
    """How a person spells the plan Orca files under this key."""
    return _SHOWN.get(key, (key,))[0]


def plan_id(provider: str) -> str:
    """One id per subscription, however the agent or the plan is spelled."""
    name = _plain(provider)
    return _plain(_AGENTS.get(name, name))


def has_plan(limits: dict | None, agent: str) -> bool:
    """Whether there is a quota to check for this agent; yes when Orca cannot say, as before."""
    try:
        _key(limits or {}, agent)
    except UnknownProvider:  # nexgen: allow reason="an agent Orca lists no plan for is the answer 'no'"
        return False
    return True


def _moment(value: object) -> datetime | None:
    """Orca's `resetsAt`, sent as epoch milliseconds or as an ISO date."""
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / (1000 if value > 1e11 else 1), timezone.utc)
        moment = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except (ValueError, OverflowError, OSError):  # nexgen: allow reason="an unreadable reset time leaves it unknown"
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _windows(entry: object) -> dict[str, dict]:
    """The readable windows of one plan: percent used, when it renews and how long it lasts."""
    found = {}
    for name in WINDOWS:
        raw = entry.get(name) if isinstance(entry, dict) else None
        used = _number(raw.get("usedPercent")) if isinstance(raw, dict) else None
        if used is not None:
            found[name] = {"used": used, "resets": _moment(raw.get("resetsAt")),
                           "minutes": _number(raw.get("windowMinutes"))}
    return found


def readings(binary: str | None) -> dict[str, dict] | None:
    """Every plan Orca lists with its readable windows, or None when Orca cannot say."""
    limits = account_limits(binary)
    if limits is None:
        return None
    return {key: _windows(value) for key, value in limits.items()
            if (value is None or isinstance(value, dict)) and not key.endswith("Target")}


def pick(plans: dict[str, dict], provider: str) -> dict:
    """This provider's windows, empty when there is nothing to read; `UnknownProvider` for a typo."""
    return plans.get(_key(plans, provider), {})


def has_room(used: dict[str, float], below: float = BELOW) -> bool:
    return all(percent < below for percent in used.values())
