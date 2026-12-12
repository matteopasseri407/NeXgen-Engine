"""The small files `nexgen local` keeps: who is in use and until when, and which processes it started.

One job: read and write them, under the lane's state directory, `models/`. `usage.json` keeps the
last use in `model` and `until`, as before, and every live use in `uses`: a card with room for two
holds two. A record written by an earlier engine has no `uses` and is read from its two fields.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import lane_state_dir

#: The gate's own log under `models/`: its stdout, and the raw answers it had to read as a call.
GATE_LOG = "gate.log"


def now() -> datetime:
    return datetime.now(timezone.utc)


def directory() -> Path:
    return lane_state_dir() / "models"


def read(name: str) -> dict:
    try:
        parsed = json.loads((directory() / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="an absent or unreadable record is no record"
        return {}
    return parsed if isinstance(parsed, dict) else {}


def write(name: str, row: dict) -> None:
    path = directory() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def forget(name: str) -> None:
    (directory() / name).unlink(missing_ok=True)


def _until(value: object) -> datetime | None:
    try:
        until = datetime.fromisoformat(str(value))
    except ValueError:  # nexgen: allow reason="an unreadable time cannot prove the model is still wanted"
        return None
    return until if until.tzinfo else until.replace(tzinfo=timezone.utc)


def _recorded() -> dict[str, str]:
    """Every use on record, whatever its age: the `uses` map, plus the last use of an older record."""
    row = read("usage.json")
    uses = row.get("uses")
    recorded = dict(uses) if isinstance(uses, dict) else {}
    if isinstance(row.get("model"), str):
        recorded[row["model"]] = row.get("until")
    return recorded


def active_uses(responding: set[str]) -> dict[str, str]:
    """Model -> until, for the uses not expired whose model still answers (a dead one holds nothing)."""
    held = {}
    for name, value in _recorded().items():
        until = _until(value)
        if until and until > now() and name in responding:
            held[name] = until.isoformat(timespec="seconds")
    return held


def last_use(held: dict[str, str]) -> dict | None:
    """The use `status` reports as `in_use`: the last one marked when it still holds, else any that does."""
    if not held:
        return None
    last = read("usage.json").get("model")
    name = last if last in held else sorted(held)[0]
    return {"model": name, "until": held[name]}


def ended_minutes(name: str) -> int | None:
    """Minutes since the use of this model ran out; None when no past use is on record."""
    until = _until(_recorded().get(name))
    return int((now() - until).total_seconds() // 60) if until and until <= now() else None


def mark_use(name: str, minutes: int, responding: set[str]) -> str:
    """Record `name` as in use for `minutes`, keeping the other uses of the models that answer.

    An expired one holds nothing (`active_uses`), but says since when its model has been left running."""
    until = (now() + timedelta(minutes=minutes)).isoformat(timespec="seconds")
    uses = {**{other: end for other, end in _recorded().items() if other in responding}, name: until}
    write("usage.json", {"model": name, "until": until, "since": now().isoformat(timespec="seconds"), "uses": uses})
    return until


def clock(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone().strftime("%H:%M")


def record_started(name: str, pid: int, identity: dict[str, str]) -> None:
    """The id with what proves whose it is (`created`, `exe`): an id alone is reused by the system."""
    started = read("started.json")
    started[name] = {"pid": pid, "started_at": now().isoformat(timespec="seconds"), **identity}
    write("started.json", started)


def started(name: str) -> dict:
    """The record of the process nexgen started for this model, or empty."""
    row = read("started.json").get(name)
    return row if isinstance(row, dict) and row.get("pid") else {}


def record_start_seconds(name: str, seconds: int) -> None:
    """How long the last successful start of this model took."""
    write("durations.json", {**read("durations.json"), name: seconds})


def start_seconds(name: str) -> int | None:
    value = read("durations.json").get(name)
    return value if isinstance(value, int) else None


def drop_started(name: str) -> None:
    started = read("started.json")
    if started.pop(name, None) is not None:
        write("started.json", started)
