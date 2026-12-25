"""How fast a plan may be used: the person's answer, today's share and the forecast.

One job: the arithmetic behind `nexgen orca quota` and the small state file it remembers. Reading Orca is
`orca_quota`'s job and the words are the CLI's. The state holds one answer per subscription, shared by every
agent on the computer, and each answer lives until the window that was tightest when it was given renews.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

from nexgen_core import orca_quota
from nexgen_core.files import atomic_write_text
from nexgen_core.paths import resolve_state_dir

STATE_NAME = "orca-quota.json"
LONG = ("weekly", "monthly")
#: Below this many days of a window, its average pace says nothing yet.
TOO_EARLY_DAYS = 0.5
#: A service may work the renewal date out again at every reading: this close, it is the same window.
SAME_WINDOW = timedelta(hours=1)


@dataclass(frozen=True)
class Forecast:
    """Where a subscription is heading: the window that matters, its days left and whether it runs out."""

    window: str | None = None
    days: int | None = None
    runs_out: bool | None = None


def local_now() -> datetime:
    return datetime.now()


def to_local(moment: datetime) -> datetime:
    return moment.astimezone().replace(tzinfo=None) if moment.tzinfo else moment


def open_windows(windows: dict, now: datetime) -> dict:
    """The windows whose renewal is known and still ahead; a stale or undated reading says nothing."""
    return {name: info for name, info in windows.items() if info["resets"] and to_local(info["resets"]) > now}


def long_windows(windows: dict, now: datetime) -> dict:
    """The open windows longer than a day: the ones that can be divided into days."""
    return {name: info for name, info in open_windows(windows, now).items()
            if name in LONG or (info["minutes"] or 0) > 1440}


def days_to_reset(today: datetime, reset: datetime, days_off=()) -> int:
    """Calendar days left to use, counting the renewal day only when it is still open at noon."""
    last = reset.date() if reset.time() > time(12, 0) else reset.date() - timedelta(days=1)
    span = range(max((last - today.date()).days + 1, 0))
    return sum((today.date() + timedelta(days=ahead)).isoformat() not in days_off for ahead in span)


def _days_left(info: dict, now: datetime, days_off) -> int:
    return max(days_to_reset(now, to_local(info["resets"]), days_off), 1)


def tightest(windows: dict, now: datetime, keep: float = 0.0, days_off=()) -> str | None:
    """The long window that allows the least today."""
    def cap(name: str) -> float:
        used = windows[name]["used"]
        return min(used + (100 - keep - used) / _days_left(windows[name], now, days_off), 100 - keep)

    return min(long_windows(windows, now), key=cap, default=None)


def _days_until_empty(info: dict, now: datetime) -> float | None:
    """At the average pace since the window started: days until it is gone, infinite if it lasts."""
    if not info["minutes"]:
        return None
    reset = to_local(info["resets"])
    elapsed = (now - (reset - timedelta(minutes=info["minutes"]))).total_seconds() / 86400
    if elapsed < TOO_EARLY_DAYS:
        return None
    remaining = (reset - now).total_seconds() / 86400
    used = info["used"]
    if used * (elapsed + remaining) <= 100 * elapsed:
        return float("inf")
    return (100 - used) * elapsed / used


def forecast(windows: dict, now: datetime, keep: float = 0.0, days_off=()) -> Forecast:
    """Every long window is paced: the first one to empty ends the subscription."""
    paces = {name: _days_until_empty(info, now) for name, info in long_windows(windows, now).items()}
    emptying = {name: left for name, left in paces.items() if left is not None and left != float("inf")}
    if emptying:
        name, runs_out = min(emptying, key=emptying.get), True
    else:
        name, runs_out = tightest(windows, now, keep, days_off), None if None in paces.values() else False
    if name is None:
        return Forecast()
    return Forecast(name, _days_left(windows[name], now, days_off), runs_out)


def state_path():
    return resolve_state_dir() / STATE_NAME


def _sound(entry: object) -> bool:
    return (isinstance(entry, dict) and entry.get("mode") in ("daily", "free")
            and isinstance(entry.get("keep"), (int, float)) and isinstance(entry.get("days_off"), list)
            and isinstance(entry.get("windows", {}), dict))


def load_state() -> tuple[dict, bool]:
    """The remembered answers, and whether a damaged file had to be set aside."""
    path, empty = state_path(), {"version": 1, "plans": {}}
    if not path.is_file():
        return empty, False
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        sound = all(_sound(entry) for entry in state["plans"].values())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return empty, True
    return (state, False) if sound else (empty, True)


def save_state(state: dict) -> None:
    atomic_write_text(state_path(), json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def answer_for(state: dict, provider: str) -> dict | None:
    return state["plans"].get(orca_quota.plan_id(provider))


def mode_of(state: dict, provider: str) -> str:
    """`ask` until the person has answered for this subscription."""
    return (answer_for(state, provider) or {}).get("mode", "ask")


def _stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _date(stamp: object) -> datetime | None:
    """A date this module wrote in the state file."""
    try:
        return datetime.fromisoformat(stamp)
    except (TypeError, ValueError):  # nexgen: allow reason="an unreadable date in the state file matches no window"
        return None


def _same_window(stamp: object, reset: datetime) -> bool:
    """Whether a remembered renewal date and the one read now belong to one window."""
    remembered = _date(stamp)
    return remembered is not None and abs(reset - remembered) < SAME_WINDOW


def _tie(entry: dict, windows: dict, now: datetime) -> bool:
    """Tie an answer to the window that is tightest now: it lives until that one renews."""
    name = tightest(windows, now, entry["keep"], entry["days_off"])
    if name is None:
        return False
    entry.update(window=name, resets_at=_stamp(windows[name]["resets"]))
    return True


def record(state: dict, provider: str, mode: str, keep: float, days_off: list, windows: dict, now: datetime) -> None:
    entry = {"mode": mode, "keep": keep, "days_off": days_off}
    _tie(entry, windows, now)
    state["plans"][orca_quota.plan_id(provider)] = entry


def _renewed(entry: dict, windows: dict, now: datetime) -> bool:
    """Its date has passed, or Orca now shows another one; a missing reading proves neither."""
    due = _date(entry.get("resets_at"))
    if due is None or to_local(due) <= now:
        return True
    reset = (windows.get(entry["window"]) or {}).get("resets")
    return reset is not None and not _same_window(entry["resets_at"], reset)


def expire(state: dict, plans: dict | None, now: datetime) -> bool:
    """Forget the answers whose window renewed, and tie those given while Orca could not say."""
    read = {orca_quota.plan_id(key): windows for key, windows in (plans or {}).items()}
    changed = False
    for plan, entry in list(state["plans"].items()):
        if not entry.get("window"):
            changed = _tie(entry, read.get(plan, {}), now) or changed
        elif _renewed(entry, read.get(plan, {}), now):
            del state["plans"][plan]
            changed = True
    return changed


def open_day(entry: dict, windows: dict, now: datetime) -> bool:
    """Remember the first reading of the day, or of a renewed window; whether anything was written."""
    today = now.date().isoformat()
    changed = entry.get("day") != today
    if changed:
        entry.update(day=today, windows={})
    memory = entry.setdefault("windows", {})
    for name, info in long_windows(windows, now).items():
        if not _same_window((memory.get(name) or {}).get("resets_at"), info["resets"]):
            memory[name] = {"start": info["used"], "resets_at": _stamp(info["resets"])}
            changed = True
    return changed


def _share_of(name: str, info: dict, entry: dict, now: datetime, below: float) -> dict:
    """What one window allows today, from the day's first reading."""
    ceiling = 100 - entry["keep"]
    start = entry["windows"][name]["start"]
    days = _days_left(info, now, entry["days_off"])
    spent = start >= ceiling
    cap = min(ceiling if spent else start + (ceiling - start) / days, below)
    tomorrow = min(info["used"] + (ceiling - info["used"]) / max(days - 1, 1), below)
    return {"window": name, "start": start, "used": info["used"], "days": days, "cap": cap,
            "tomorrow": tomorrow, "left": max(cap - info["used"], 0.0),
            "reason": "over" if spent or info["used"] >= cap else "ok"}


def today_share(entry: dict, windows: dict, now: datetime, below: float) -> dict:
    """Today's verdict: the window already over, else the one with the lowest cap. Call `open_day` first."""
    shares = [_share_of(name, info, entry, now, below) for name, info in long_windows(windows, now).items()]
    over = [share for share in shares if share["reason"] == "over"]
    if over:
        deciding = min(over, key=lambda share: share["cap"] - share["used"])
    else:
        deciding = min(shares, key=lambda share: share["cap"], default={"reason": "ok"})
    if now.date().isoformat() in entry["days_off"]:
        return {**deciding, "reason": "excluded"}
    return deciding
