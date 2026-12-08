"""Which running processes use a folder: their program, their script or their working directory is in it.

nexgen: one-job reason="list the running processes with the paths each one uses, and say which of them use a folder"
One job: answer who would be hurt if a folder were deleted now. Removing a checkout
whose Python environment a process was running left it half deleted, so a caller that
deletes asks here first. Reads only: nothing is ever signalled or stopped.

Linux reads `/proc`; Windows is read by `folder_users_windows`, with no new dependency. A process of another user or an elevated one cannot be
read and is left out; when the reading itself does not work (it cannot even find this
process's own folder, or the system is neither of the two) `Unreadable` is raised,
because "nobody found" must never mean "nobody looked".
"""
from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


class Unreadable(Exception):
    """The running processes cannot be listed, so no folder can be called unused."""


@dataclass(frozen=True)
class Process:
    """One process and the paths it uses: program, first argument, working directory."""

    pid: int
    name: str
    paths: tuple[str, ...]


def _forms(path: str) -> set[str]:
    """A path as written and as the disk resolves it: a venv's python is a link out of it."""
    return {os.path.normcase(os.path.normpath(path)), os.path.normcase(os.path.realpath(path))}


def using(folder: Path, processes: list[Process]) -> list[Process]:
    """The processes with at least one of their paths in `folder`."""
    roots = _forms(str(folder))
    return [process for process in processes
            if any(form == root or form.startswith(root + os.sep)
                   for path in process.paths for form in _forms(path) for root in roots)]


def _command_paths(argv: list[str], cwd: str) -> list[str]:
    """The program and the script of a command line, when they are written as paths."""
    found = []
    for word in argv[:2]:
        if word.startswith("-") or not ("/" in word or os.sep in word):
            continue
        if os.path.isabs(word):
            found.append(word)
        elif cwd:
            found.append(os.path.join(cwd, word))
    return found


def linux_processes(proc: Path = Path("/proc"), readlink: Callable[[str], str] = os.readlink) -> list[Process]:
    """Every process this user may read under `proc`."""

    def link(path: Path) -> str:
        try:
            return readlink(str(path))
        except OSError:  # nexgen: allow reason="another user's process, or one that just ended, is not readable"
            return ""

    def words(path: Path) -> list[str]:
        try:
            return [part.decode("utf-8", "replace") for part in path.read_bytes().split(b"\0") if part]
        except OSError:  # nexgen: allow reason="another user's process, or one that just ended, is not readable"
            return []

    try:
        folders = [entry for entry in proc.iterdir() if entry.name.isdigit()]
    except OSError as exc:
        raise Unreadable(str(exc)) from exc
    found = []
    for entry in folders:
        cwd, exe, argv = link(entry / "cwd"), link(entry / "exe"), words(entry / "cmdline")
        # An activated environment runs a python whose program and arguments never name it.
        venv = [word.partition("=")[2] for word in words(entry / "environ") if word.startswith("VIRTUAL_ENV=")]
        paths = tuple(p for p in (exe, cwd, *_command_paths(argv, cwd), *venv) if p)
        if paths:
            name = os.path.basename(argv[0] if argv else exe) or "?"
            found.append(Process(int(entry.name), name, paths))
    return found


def windows_processes() -> list[Process]:
    """Every process this user may open, with its program, script and working directory."""
    from nexgen_core import folder_users_windows

    try:
        rows = folder_users_windows.rows()
    except OSError as exc:
        raise Unreadable(str(exc)) from exc
    found = []
    for pid, exe, cwd, argv in rows:
        paths = tuple(p for p in (exe, cwd, *_command_paths(argv, cwd)) if p)
        if paths:
            found.append(Process(pid, os.path.basename(exe) or "?", paths))
    return found


def running() -> list[Process]:
    """This computer's processes, proven readable by finding this one in its own folder."""
    if os.name == "nt":
        found = windows_processes()
    elif os.path.isdir("/proc/self"):
        found = linux_processes()
    else:
        raise Unreadable("this system has no way to list them here")
    here = _forms(os.getcwd())
    own = next((p for p in found if p.pid == os.getpid()), None)
    if own is None or not any(_forms(path) & here for path in own.paths):
        raise Unreadable("this process's own folder could not be read back")
    return found
