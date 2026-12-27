"""When `nexgen local work` must stop by itself.

One job: answer "may the next turn start?": a stop asked, the end time passed, a game open, a person at the
computer, memory short. The thresholds are the `work:` block of `local-models.yaml`. A measure this system does
not give is named once and never guessed.
"""
from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from nexgen_core.i18n import t

from . import video_memory
from .config import lane_state_dir
from .models_config import DEFAULT_GAME_PROCESSES, models_file, read_document
from .work_list import WorkError


@dataclass(frozen=True)
class Settings:
    bot: str = ""
    #: Keyboard and mouse still for this many minutes mean nobody is there; 0 turns the check off.
    idle_minutes: float = 10
    min_free_gb: float = 4
    max_commit_percent: float = 90
    game_processes: tuple[str, ...] = DEFAULT_GAME_PROCESSES


def settings() -> Settings:
    """The `work:` block and `game_processes` of this computer's file; the defaults when there is none."""
    path = models_file()
    document = read_document(path) if path.is_file() else {}
    document = document if isinstance(document, dict) else {}
    block = document.get("work") or {}
    defaults = Settings()
    numbers = ("idle_minutes", "min_free_gb", "max_commit_percent")
    if not (isinstance(block, dict) and set(block) <= {"bot", *numbers} and isinstance(block.get("bot", ""), str)
            and all(type(block[key]) in (int, float) and block[key] >= 0 for key in numbers if key in block)):
        raise WorkError("invalid_config", t("`work` in {path} takes only: bot, {names}", path=path, names=", ".join(numbers)))
    games = document.get("game_processes", list(defaults.game_processes))
    return Settings(**block, game_processes=tuple(str(name) for name in games or ()))


def stop_file() -> Path:
    return lane_state_dir() / "work.stop"


def end_time(text: str, now: datetime | None = None) -> datetime:
    """`HH:MM` (the next one) or an ISO date and time, in local time."""
    now = now or datetime.now()
    try:
        if len(text) <= 5:
            clock = datetime.strptime(text, "%H:%M")
            when = now.replace(hour=clock.hour, minute=clock.minute, second=0, microsecond=0)
            return when if when > now else when + timedelta(days=1)
        when = datetime.fromisoformat(text)
    except ValueError as exc:
        raise WorkError("invalid_until", t("`--until` takes HH:MM or a date and time like 2030-01-31T07:00")) from exc
    return when.astimezone().replace(tzinfo=None) if when.tzinfo else when


def idle_seconds() -> float | None:
    """Seconds since the last key or mouse move; None where this system does not say (Linux, a service session)."""
    if os.name != "nt":
        return None

    class _Last(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    session = ctypes.c_uint()
    kernel = ctypes.windll.kernel32
    if not kernel.ProcessIdToSessionId(os.getpid(), ctypes.byref(session)) or session.value == 0:
        return None
    last = _Last(ctypes.sizeof(_Last))
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)):
        return None
    return ((kernel.GetTickCount() - last.dwTime) & 0xFFFFFFFF) / 1000


def memory() -> tuple[float | None, float | None]:
    """Free RAM in GB and, on Windows, the share of memory already promised to programs; None when unknown."""
    if os.name == "nt":
        class _Status(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_uint), ("dwMemoryLoad", ctypes.c_uint),
                        *[(name, ctypes.c_ulonglong) for name in
                          ("total", "free", "commit_total", "commit_free", "virtual", "virtual_free", "extended")]]

        status = _Status(dwLength=ctypes.sizeof(_Status))
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None, None
        return status.free / 2**30, 100 * (status.commit_total - status.commit_free) / status.commit_total
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 2**20, None
    except OSError:  # nexgen: allow reason="no /proc: the memory is unknown, and `unmeasured` says so"
        pass
    return None, None


def unmeasured(rules: Settings) -> list[str]:
    """What this computer cannot measure, to be said once at the start."""
    said = []
    if rules.idle_minutes and idle_seconds() is None:
        said.append(t("This system does not say whether a person is at the computer: that stop is off"))
    if memory()[0] is None:
        said.append(t("This system does not say how much memory is free: that stop is off"))
    return said


def reason_to_stop(rules: Settings, until: datetime | None) -> str | None:
    """Why the next turn must not start, or None."""
    if stop_file().exists():
        return t("a stop was asked (`nexgen local work --stop`)")
    if until and datetime.now() >= until:
        return t("the end time has passed")
    game = video_memory.game_running(rules.game_processes)
    if game:
        return t("a game is open ({name})", name=game)
    idle = idle_seconds()
    if rules.idle_minutes and idle is not None and idle < rules.idle_minutes * 60:
        return t("a person is at the computer (work.idle_minutes: {minutes})", minutes=rules.idle_minutes)
    free, promised = memory()
    if free is not None and free < rules.min_free_gb:
        return t("memory is short: {free} GB free", free=round(free, 1))
    if promised is not None and promised > rules.max_commit_percent:
        return t("memory is short: {percent}% of it is promised to programs", percent=round(promised))
    return None
