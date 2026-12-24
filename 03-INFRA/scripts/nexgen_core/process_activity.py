"""What a process is doing right now: the paths it uses, its processor time, its connections.

nexgen: one-job reason="read what tells a running process from an idle one, on the three systems"
One job: the facts `leftover_programs` judges beside `process_table`'s rows. Reads only, and
whatever cannot be read is missing or None, never zero. Windows is read by
`folder_users_windows`, Linux from `/proc`, macOS through `ps`, `lsof` and `launchctl`.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from nexgen_core import folder_users, process_table
from nexgen_core.folder_users import Unreadable
from nexgen_core.process_table import Entry
from nexgen_core.processes import no_window_kwargs

Paths = dict[int, tuple[str, ...]]


def _run(*argv: str, empty: int = 0) -> str | None:
    """A command's output; None when it could not answer. `empty` is an exit code that means "none"."""
    try:
        done = subprocess.run(list(argv), capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=30, check=False, stdin=subprocess.DEVNULL,
                              env={**os.environ, "LC_ALL": "C"}, **no_window_kwargs())
    except (OSError, subprocess.SubprocessError):  # nexgen: allow reason="unreadable is the answer"
        return None
    return done.stdout if done.returncode in (0, empty) else None


def mac_view(uid: int | None = None) -> tuple[list[Entry], Paths]:
    """macOS: the rows and the paths each uses. A launchd job is its manager's, like a systemd unit."""
    uid = os.getuid() if uid is None else uid
    listed = _run("ps", "-axww", "-o", "pid=,ppid=,uid=,lstart=,command=")
    folders = _run("lsof", "-d", "cwd", "-Fpn", empty=1)
    jobs = _run("launchctl", "list")
    if not listed or folders is None or jobs is None:
        raise Unreadable("ps, lsof or launchctl did not answer")
    cwd, pid = {}, 0
    for line in folders.splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
        elif line.startswith("n"):
            cwd[pid] = line[1:]
    services = {int(w[0]): w[-1] for w in (line.split() for line in jobs.splitlines()) if w and w[0].isdigit()}
    entries, paths = [], {}
    for line in listed.splitlines():
        words = line.split()
        if len(words) < 9:
            continue
        number, argv = int(words[0]), tuple(words[8:])
        try:
            created = time.mktime(time.strptime(" ".join(words[3:8]), "%a %b %d %H:%M:%S %Y"))
        except ValueError:  # nexgen: allow reason="an unknown start time keeps the process"
            created = None
        unit = f"{services[number]}.service" if number in services else ""
        entries.append(Entry(number, int(words[1]), os.path.basename(argv[0]), argv, created,
                             int(words[2]) == uid, unit))
        used = (argv[0], cwd.get(number, ""), *folder_users._command_paths(list(argv), cwd.get(number, "")))
        paths[number] = tuple(p for p in used if os.path.isabs(p))
    return entries, paths


def view() -> tuple[list[Entry], Paths]:
    """This computer's processes and the paths each uses (program, working directory, script)."""
    if sys.platform == "darwin":
        return mac_view()
    return process_table.running(), {p.pid: p.paths for p in folder_users.running()}


def _clock(text: str) -> float:
    """`ps` processor time, `[[days-]hours:]minutes:seconds`, in seconds."""
    days, _, rest = text.rpartition("-")
    total = 0.0
    for part in rest.split(":"):
        total = total * 60 + float(part)
    return total + int(days or 0) * 86400


def linux_cpu_seconds(pids: list[int], proc: Path = Path("/proc"), ticks: int | None = None) -> dict[int, float]:
    ticks = ticks or os.sysconf("SC_CLK_TCK")
    found = {}
    for pid in pids:
        try:
            fields = (proc / str(pid) / "stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()
            found[pid] = (int(fields[11]) + int(fields[12])) / ticks
        except (OSError, ValueError, IndexError):  # nexgen: allow reason="left out means unreadable"
            continue
    return found


def cpu_seconds(pids: list[int]) -> dict[int, float]:
    """Processor time used so far by each; a process that cannot be read is left out."""
    if os.name == "nt":
        from nexgen_core import folder_users_windows

        return folder_users_windows.cpu_seconds(pids)
    if sys.platform != "darwin":
        return linux_cpu_seconds(pids)
    listed = _run("ps", "-o", "pid=,time=", "-p", ",".join(map(str, pids)), empty=1) or ""
    return {int(w[0]): _clock(w[1]) for w in (line.split() for line in listed.splitlines()) if len(w) == 2}


def linux_connected(pids: list[int], proc: Path = Path("/proc")) -> set[int] | None:
    """Which of `pids` holds an established TCP connection; None when one of them cannot be asked."""
    found = set()
    for pid in pids:
        base = proc / str(pid)
        try:
            sockets = set()
            for name in ("tcp", "tcp6"):  # per process: it may live in a network namespace of its own
                table = base / "net" / name
                if table.exists():
                    rows = (line.split() for line in table.read_text(encoding="ascii").splitlines()[1:])
                    sockets |= {f"socket:[{row[9]}]" for row in rows if len(row) > 9 and row[3] == "01"}
            if any(os.readlink(str(link)) in sockets for link in (base / "fd").iterdir()):
                found.add(pid)
        except OSError:  # nexgen: allow reason="None says the connections were not readable"
            return None
    return found


def connected(pids: list[int]) -> set[int] | None:
    """Which of `pids` somebody is connected to, or connects from; None when it cannot be known."""
    if os.name == "nt":
        from nexgen_core import folder_users_windows

        try:
            return folder_users_windows.connected() & set(pids)
        except OSError:  # nexgen: allow reason="None says the connections were not readable"
            return None
    if sys.platform != "darwin":
        return linux_connected(pids)
    listed = _run("lsof", "-nP", "-iTCP", "-sTCP:ESTABLISHED", "-Fp", empty=1)
    if listed is None:
        return None
    return {int(line[1:]) for line in listed.splitlines() if line.startswith("p")} & set(pids)
