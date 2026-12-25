"""Whether a provider's plan still has room, as `orca account list --json` says.

nexgen: one-job reason="answer one yes or no for an automation's precheck from Orca's public account list, with no model"
One job: read the session, week and month windows of one provider and nothing else. The engine keeps no
cache, asks no provider and reads no credential: when Orca cannot say, the answer is "unknown" and the
caller decides which side is safe. A name Orca's list does not hold is not "unknown" but a mistake.
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, time, timedelta, timezone

from nexgen_core.files import atomic_write_text
from nexgen_core.paths import resolve_state_dir
from nexgen_core.processes import no_window_kwargs

WINDOWS = ("session", "weekly", "monthly")
BELOW = 95.0
#: Orca refreshes a stale reading before it answers; Orca's own precheck limit is 60 seconds.
TIMEOUT_SECONDS = 45
#: Where Orca files the reading of an agent whose id is not the key it uses.
_AGENTS = {"opencode": "opencodeGo", "opencode2": "opencodeGo"}
#: How a key of Orca's list is shown to a person when it is not spelled as the agent is.
_SHOWN = {"opencodeGo": ("opencode", "opencode-go")}
STATE_NAME = "orca-quota.json"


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


def has_plan(limits: dict | None, agent: str) -> bool:
    """Whether there is a quota to check for this agent; yes when Orca cannot say, as before."""
    try:
        _key(limits or {}, agent)
    except UnknownProvider:  # nexgen: allow reason="an agent Orca lists no plan for is the answer 'no'"
        return False
    return True


def _when(value: object) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):  # nexgen: allow reason="an unreadable reset time leaves the window unknown"
        return None


def _entry(value: object) -> dict[str, dict]:
    if not isinstance(value, dict):
        return {}
    found = {}
    for name in WINDOWS:
        raw = value.get(name)
        used = raw.get("usedPercent") if isinstance(raw, dict) else None
        if isinstance(used, (int, float)) and not isinstance(used, bool):
            minutes = raw.get("windowMinutes")
            found[name] = {"used": float(used), "resets": _when(raw.get("resetsAt")),
                           "minutes": float(minutes) if isinstance(minutes, (int, float)) else None}
    return found


def readings(binary: str | None, provider: str | None = None) -> dict | None:
    limits = account_limits(binary)
    if limits is None:
        return None
    if provider is None:
        return {key: _entry(value) for key, value in limits.items()
                if (value is None or isinstance(value, dict)) and not key.endswith("Target")}
    try:
        key = _key(limits, provider)
        found = _entry(limits[key]) if key is not None else {}
    except (TypeError, AttributeError):  # nexgen: allow reason="a plan with no readable windows is 'unknown'"
        return None
    return found or None


def has_room(used: dict[str, float], below: float = BELOW) -> bool:
    return all(percent < below for percent in used.values())


def local_now() -> datetime:
    return datetime.now()


def to_local(moment: datetime) -> datetime:
    return moment.astimezone().replace(tzinfo=None) if moment.tzinfo else moment


def state_path():
    return resolve_state_dir() / STATE_NAME


def agent_key(provider: str) -> str:
    return _plain(_AGENTS.get(_plain(provider), provider))


def load_state() -> tuple[dict, bool]:
    path = state_path()
    if not path.is_file():
        return {"version": 1, "agents": {}}, False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("agents"), dict):
            raise ValueError("not an agent table")
    except (OSError, ValueError):
        return {"version": 1, "agents": {}}, True
    return data, False


def save_state(state: dict) -> None:
    atomic_write_text(state_path(), json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def days_to_reset(today: datetime, reset: datetime, days_off: list[str] | tuple[str, ...] = ()) -> int:
    start, end = today.date(), reset.date()
    last = end if reset.time() > time(12, 0) else end - timedelta(days=1)
    if last < start:
        return 0
    return sum(1 for shift in range((last - start).days + 1)
               if (start + timedelta(days=shift)).isoformat() not in set(days_off))


def daily_answer(entry: dict, found: dict[str, dict], below: float = BELOW) -> dict:
    now, keep = local_now(), float(entry.get("keep", 0))
    today, days_off = now.date().isoformat(), list(entry.get("days_off") or [])
    day_changed = entry.get("day") != today
    entry["day"], memory, changed, candidates = today, entry.setdefault("windows", {}), False, []
    for name, info in found.items():
        reset = info.get("resets")
        if not reset or not (name in ("weekly", "monthly") or (info.get("minutes") or 0) > 1440):
            continue
        local_reset = to_local(reset)
        if local_reset <= now:
            continue
        stamp = local_reset.isoformat(timespec="seconds")
        stored = memory.get(name)
        if day_changed or not isinstance(stored, dict) or stored.get("resets_at") != stamp:
            stored, changed = {"start": info["used"], "resets_at": stamp}, True
            memory[name] = stored
        start = float(stored.get("start", info["used"]))
        days, spent = max(days_to_reset(now, local_reset, days_off), 1), start >= 100 - keep
        cap = min(100 - keep, below) if spent else min(start + (100 - keep - start) / days, below)
        candidates.append({"window": name, "start": start, "used": info["used"], "days": days,
                           "cap": cap, "spent": spent})
    excluded = today in set(days_off)
    over = [item for item in candidates if item["spent"] or item["used"] >= item["cap"]]
    deciding = min(over or candidates, key=lambda item: item["cap"] - item["used"] if over else item["cap"],
                   default=None)
    answer = {"reason": "excluded" if excluded else "over" if over else "ok", "changed": day_changed or changed}
    if deciding:
        tomorrow = min(deciding["used"] + (100 - keep - deciding["used"]) / max(deciding["days"] - 1, 1), below)
        answer.update({key: deciding[key] for key in ("window", "start", "used", "days", "cap")})
        answer.update(tomorrow=tomorrow, left=max(deciding["cap"] - deciding["used"], 0.0))
    return answer
