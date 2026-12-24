"""Each running process with its parent, command line and start time, on Linux and Windows.

nexgen: one-job reason="list the running processes with what is needed to walk their parents"
One job: the rows `orphan_helpers` judges. Reads only. Linux reads `/proc`; Windows is read
by `folder_users_windows`. A process that exists but cannot be read stays in the table with
an empty command line, because a parent that cannot be read is not a parent that is gone.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from nexgen_core.folder_users import Unreadable


@dataclass(frozen=True)
class Entry:
    pid: int
    ppid: int
    name: str
    argv: tuple[str, ...] = ()
    created: float | None = None  #: seconds since 1970; None when the system would not say
    mine: bool = False  #: this user may be the one who stops it
    unit: str = ""  #: Linux: the last part of its cgroup


def linux_table(proc: Path = Path("/proc"), ticks: int | None = None, uid: int | None = None) -> list[Entry]:
    ticks = ticks or os.sysconf("SC_CLK_TCK")
    uid = os.getuid() if uid is None else uid
    try:
        boot = next(float(line.split()[1])
                    for line in (proc / "stat").read_text(encoding="utf-8", errors="replace").splitlines()
                    if line.startswith("btime "))
        folders = [entry for entry in proc.iterdir() if entry.name.isdigit()]
    except (OSError, StopIteration, ValueError, IndexError) as exc:
        raise Unreadable(str(exc) or "no boot time in /proc/stat") from exc
    found = []
    for folder in folders:
        try:
            head, _, tail = (folder / "stat").read_text(encoding="utf-8", errors="replace").rpartition(")")
            fields = tail.split()
            if fields[0] in ("Z", "X"):  # ended, only waiting to be collected by its parent: not running
                continue
            ppid, started = int(fields[1]), boot + int(fields[19]) / ticks
            mine = folder.stat().st_uid == uid
        except (OSError, ValueError, IndexError):  # nexgen: allow reason="a process that just ended"
            continue
        try:
            argv = tuple(w.decode("utf-8", "replace") for w in (folder / "cmdline").read_bytes().split(b"\0") if w)
            unit = (folder / "cgroup").read_text(encoding="utf-8", errors="replace").strip().rsplit("/", 1)[-1]
        except OSError:  # nexgen: allow reason="another user's process shows less of itself"
            argv, unit = (), ""
        found.append(Entry(int(folder.name), ppid, head.partition("(")[2], argv, started, mine, unit))
    return found


def windows_table() -> list[Entry]:
    from nexgen_core import folder_users_windows

    try:
        rows = folder_users_windows.table()
    except OSError as exc:
        raise Unreadable(str(exc)) from exc
    return [Entry(pid, ppid, os.path.basename(exe), tuple(argv), created, bool(argv))
            for pid, ppid, exe, argv, created in rows]


def environment(pid: int) -> dict[str, str] | None:
    """A process's environment, or None when it cannot be read."""
    try:
        if os.name == "nt":
            from nexgen_core import folder_users_windows

            words = folder_users_windows.environment(pid)
        else:
            words = Path(f"/proc/{pid}/environ").read_bytes().decode("utf-8", "replace").split("\0")
    except OSError:  # nexgen: allow reason="unreadable is its own answer: the caller leaves it alone and counts it"
        return None
    return None if words is None else dict(word.split("=", 1) for word in words if "=" in word[1:])


def running() -> list[Entry]:
    """This computer's processes, proven readable by finding this one with its parent."""
    if os.name == "nt":
        found = windows_table()
    elif os.path.isdir("/proc/self"):
        found = linux_table()
    else:
        raise Unreadable("this system has no way to list them here")
    if not any(e.pid == os.getpid() and e.ppid == os.getppid() and e.argv for e in found):
        raise Unreadable("this process could not be read back")
    return found
