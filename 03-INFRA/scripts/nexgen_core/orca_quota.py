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
LONG = ("weekly", "monthly")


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
        moment = datetime.fromtimestamp(value / (1000 if abs(value) > 1e11 else 1), timezone.utc) if isinstance(value, (int, float)) and not isinstance(value, bool) else datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):  # nexgen: allow reason="an unreadable reset time leaves the window unknown"
        return None


def _entry(value: object) -> dict[str, dict]:
    source = value if isinstance(value, dict) else {}
    return {name: {"used": float(used), "resets": _when(raw.get("resetsAt")), "minutes": float(m) if isinstance(m := raw.get("windowMinutes"), (int, float)) else None} for name in WINDOWS if isinstance(raw := source.get(name), dict) and isinstance(used := raw.get("usedPercent"), (int, float)) and not isinstance(used, bool)}


def readings(binary: str | None) -> dict | None:
    limits = account_limits(binary)
    return None if limits is None else {key: _entry(value) for key, value in limits.items() if (value is None or isinstance(value, dict)) and not key.endswith("Target")}


def pick(plans: dict, provider: str) -> dict:
    found = next((value for key, value in plans.items() if _plain(key) == _plain(_AGENTS.get(_plain(provider), provider))), None)
    if plans and found is None:
        raise UnknownProvider(sorted(shown for key in plans for shown in _SHOWN.get(key, (key,))))
    return found or {}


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
        ok = isinstance(data, dict) and isinstance(data.get("agents"), dict) and isinstance(data.get("pace"), (dict, type(None)))
    except (OSError, ValueError):
        data, ok = None, False
    return (data, False) if ok else ({"version": 1, "agents": {}}, True)


def save_state(state: dict) -> None:
    atomic_write_text(state_path(), json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def days_to_reset(today: datetime, reset: datetime, days_off=()) -> int:
    start, last = today.date(), reset.date() if reset.time() > time(12, 0) else reset.date() - timedelta(days=1)
    off = set(days_off)
    return sum((start + timedelta(days=i)).isoformat() not in off for i in range(max((last - start).days + 1, 0)))


def anchor(found: dict, now: datetime, keep: float = 0.0, days_off=()):
    caps = [(min(info["used"] + (100 - keep - info["used"]) / max(days_to_reset(now, to_local(info["resets"]), days_off), 1), 100 - keep), name, info["resets"])
            for name, info in found.items() if info.get("resets") and (name in LONG or (info.get("minutes") or 0) > 1440) and to_local(info["resets"]) > now]
    if not caps:
        return None, None
    _, name, reset = min(caps, key=lambda item: item[0])
    return name, reset.astimezone(timezone.utc).isoformat(timespec="seconds")


def pace_state(state: dict) -> str:
    pace = state.get("pace")
    return pace["mode"] if isinstance(pace, dict) and pace.get("mode") in ("daily", "free") else "ask"


def refresh(state: dict, plans: dict | None, now: datetime) -> bool:
    pace = state.get("pace")
    if not isinstance(pace, dict):
        return False
    found = next((f for key, f in (plans or {}).items() if agent_key(key) == pace.get("plan")), None)
    if not pace.get("window"):
        pace["window"], pace["resets_at"] = anchor(found or {}, now, float(pace.get("keep", 0)), pace.get("days_off") or [])
        return bool(pace["window"])
    reset = ((found or {}).get(pace["window"]) or {}).get("resets")
    fresh = bool((due := _when(pace.get("resets_at"))) and to_local(due) > now) if plans is None else bool(
        reset is not None and reset.astimezone(timezone.utc).isoformat(timespec="seconds") == pace.get("resets_at") and to_local(reset) > now)
    if not fresh:
        state.pop("pace", None)
    return not fresh


def outlook(found: dict, now: datetime, name: str | None = None, keep: float = 0.0, days_off=()):
    name = name or anchor(found, now, keep, days_off)[0]
    info = found.get(name or "") or {}
    reset, minutes = info.get("resets"), info.get("minutes")
    if not reset or not minutes:
        return name, None, None, "too_early"
    local, days = to_local(reset), max(days_to_reset(now, to_local(reset), days_off), 1)
    elapsed = (now - (local - timedelta(minutes=minutes))).total_seconds() / 86400
    runs_out = None if elapsed < 0.5 else info["used"] * (1 + (local - now).total_seconds() / 86400 / elapsed) > 100
    return name, days, runs_out, "too_early" if runs_out is None else "runs_out" if runs_out else "lasts"


def daily_answer(entry: dict, found: dict[str, dict], below: float = BELOW, keep: float = 0.0, days_off=()) -> dict:
    now, today = (now := local_now()), now.date().isoformat()
    changed = entry.get("day") != today
    entry["day"], memory, candidates = today, entry.setdefault("windows", {}), []
    for name, info in found.items():
        if not (reset := info.get("resets")) or not (name in LONG or (info.get("minutes") or 0) > 1440) or to_local(reset) <= now:
            continue
        local = to_local(reset)
        stamp, stored = local.isoformat(timespec="seconds"), memory.get(name)
        if changed or not isinstance(stored, dict) or stored.get("resets_at") != stamp:
            stored, changed = {"start": info["used"], "resets_at": stamp}, True
            memory[name] = stored
        days, spent = max(days_to_reset(now, local, days_off), 1), (start := float(stored.get("start", info["used"]))) >= 100 - keep
        cap = min(100 - keep, below) if spent else min(start + (100 - keep - start) / days, below)
        candidates.append({"window": name, "start": start, "used": info["used"], "days": days, "cap": cap, "spent": spent})
    excluded, over = today in set(days_off), [i for i in candidates if i["spent"] or i["used"] >= i["cap"]]
    deciding = min(over or candidates, key=lambda i: i["cap"] - i["used"] if over else i["cap"], default=None)
    answer = {"reason": "excluded" if excluded else "over" if over else "ok", "changed": changed}
    if deciding:
        answer.update({key: deciding[key] for key in ("window", "start", "used", "days", "cap")}, tomorrow=min(deciding["used"] + (100 - keep - deciding["used"]) / max(deciding["days"] - 1, 1), below), left=max(deciding["cap"] - deciding["used"], 0.0))
    return answer
