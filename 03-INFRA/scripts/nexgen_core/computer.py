"""What the person is doing and how much memory there is, read only when somebody asks.

One job: answer those questions for `heavy_slots` with plain system calls, leaving nothing
running. A person that cannot be read counts as at the computer; a Linux machine with no
graphical session counts as nobody there.
"""
from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Mapping
from typing import Any

from nexgen_core.processes import no_window_kwargs

PLAYING, PRESENT, AWAY = "playing", "present", "away"
#: Forces the answer, for a person who wants to say "I am away, take it all" and for trials.
PERSON_VAR = "NEXGEN_PERSON"
IDLE_SECONDS = 900
_job: Any = None


def person_state(env: Mapping[str, str] | None = None) -> str:
    """Playing (something full screen), present (input in the last 15 minutes) or away."""
    forced = (os.environ if env is None else env).get(PERSON_VAR, "").strip()
    if forced in (PLAYING, PRESENT, AWAY):
        return forced
    try:
        return _windows_person() if os.name == "nt" else _linux_person()
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):  # nexgen: allow reason="unreadable means a person may be there, the careful answer"
        return PRESENT


def _windows_person() -> str:
    """The shell says locked or full screen; the last key or mouse move says idle."""
    import ctypes
    from ctypes import wintypes

    class LastInput(ctypes.Structure):
        _fields_ = [("size", wintypes.UINT), ("tick", wintypes.DWORD)]

    state = ctypes.c_int()
    if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)):  # type: ignore[attr-defined]
        raise OSError("no notification state")
    if state.value == 1:  # locked, screen saver, another user's turn
        return AWAY
    if state.value in (2, 3, 4):  # full screen, Direct3D full screen, presentation
        return PLAYING
    last = LastInput(ctypes.sizeof(LastInput))
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)):  # type: ignore[attr-defined]
        raise OSError("no last input")
    idle_ms = (ctypes.windll.kernel32.GetTickCount() - last.tick) & 0xFFFFFFFF  # type: ignore[attr-defined]
    return AWAY if idle_ms >= IDLE_SECONDS * 1000 else PRESENT


def _ask(*argv: str) -> str:
    """The output of a small system query; any failure raises."""
    return subprocess.run(argv, capture_output=True, text=True, timeout=2, check=True, **no_window_kwargs()).stdout


def _linux_person() -> str:
    """logind says whether there is a graphical session, locked or idle; X says full screen."""
    screens = []
    for line in _ask("loginctl", "list-sessions", "--no-legend").splitlines():
        shown = _ask("loginctl", "show-session", line.split()[0], "-p", "Type", "-p", "LockedHint",
                     "-p", "IdleHint", "-p", "IdleSinceHint", "-p", "Display")
        session = dict(part.split("=", 1) for part in shown.splitlines() if "=" in part)
        if session.get("Type") in ("x11", "wayland", "mir"):
            screens.append(session)
    unlocked = [s for s in screens if s.get("LockedHint") != "yes"]
    if not unlocked:
        return AWAY
    session = unlocked[0]
    if session.get("IdleHint") == "yes" and time.time() - int(session.get("IdleSinceHint") or 0) / 1e6 >= IDLE_SECONDS:
        return AWAY
    display = session.get("Display")
    if display:
        window = _ask("xprop", "-display", display, "-root", "_NET_ACTIVE_WINDOW").split()[-1]
        if "_NET_WM_STATE_FULLSCREEN" in _ask("xprop", "-display", display, "-id", window, "_NET_WM_STATE"):
            return PLAYING
    return PRESENT


def memory() -> tuple[int, int, int, int]:
    """Bytes of memory: installed, free now, committed, and the most that can be committed."""
    if os.name != "nt":
        with open("/proc/meminfo", encoding="ascii") as info:
            kb = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in info}
        limit = kb["MemTotal"] + kb["SwapTotal"]
        return kb["MemTotal"], kb["MemAvailable"], limit - kb["MemAvailable"] - kb["SwapFree"], limit
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in
            ("total", "free", "limit", "uncommitted", "virtual", "virtual_free", "extended")]

    status = Status(ctypes.sizeof(Status))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
        raise OSError("no memory status")
    return status.total, status.free, status.limit - status.uncommitted, status.limit


def start_measuring() -> None:
    """On Windows, put this process in a job object once, so its whole tree's peak can be read."""
    global _job
    if os.name != "nt" or _job is not None:
        return
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32")  # type: ignore[attr-defined]
    kernel32.CreateJobObjectW.restype = kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel32.CreateJobObjectW(None, None)
    if job and kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess()):
        _job = job  # never closed by hand: no limit is set, so nothing is ever killed by it


def peak_bytes() -> int:
    """The most memory this run and what it started have used; 0 when it cannot be read."""
    if os.name != "nt":
        import resource

        return sum(resource.getrusage(who).ru_maxrss * 1024 for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
    if _job is None:
        return 0
    import ctypes
    from ctypes import wintypes

    info = (ctypes.c_size_t * 18)()  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION; the last word is the job's peak
    kernel32 = ctypes.WinDLL("kernel32")  # type: ignore[attr-defined]
    kernel32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                   wintypes.DWORD, ctypes.c_void_p]
    size = 144 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.sizeof(info)
    ok = kernel32.QueryInformationJobObject(_job, 9, ctypes.byref(info), size, None)
    return int(info[size // ctypes.sizeof(ctypes.c_size_t) - 1]) if ok else 0
