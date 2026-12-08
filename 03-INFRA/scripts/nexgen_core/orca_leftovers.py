"""Orca terminals nobody has heard from for a day, and projects whose folder is gone.

nexgen: one-job reason="list idle terminals and missing project folders from Orca's public commands"
One job: read them with `orca terminal list`, `orca worktree ps` and `orca project setups`,
and close one idle terminal when the caller was asked to. A project is never removed here:
the command Orca offers for it is only printed.
"""
from __future__ import annotations

import os
import time
from dataclasses import asdict, dataclass

from nexgen_core import clean_keep, orca_workspaces

IDLE_HOURS = 24


@dataclass
class IdleTerminal:
    handle: str
    title: str
    path: str
    hours: int
    verdict: str = "idle"  #: `idle`, then `closed` or `refused`
    reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class MissingProject:
    name: str
    path: str
    command: str

    def to_dict(self) -> dict:
        return asdict(self)


def idle_terminals(binary: str, keep: tuple[str, ...] = (), *, now: float | None = None) -> list[IdleTerminal]:
    """Terminals with no output for more than a day, outside bots' homes and pinned or open workspaces."""
    now = time.time() if now is None else now
    rows = {orca_workspaces.key(str(w.get("worktreeId"))): w for w in orca_workspaces.workspaces(binary)}
    mine = os.environ.get("ORCA_TERMINAL_HANDLE")
    found = []
    for terminal in orca_workspaces.terminals(binary):
        handle = str(terminal.get("handle") or "")
        row = rows.get(orca_workspaces.key(str(terminal.get("worktreeId"))), {})
        last = terminal.get("lastOutputAt") or row.get("lastActivityAt")
        if not handle or handle == mine or row.get("botHome") or row.get("isPinned") or row.get("isActive") \
                or not isinstance(last, (int, float)):
            continue
        hours = int((now - last / 1000) // 3600)
        title = str(terminal.get("title") or row.get("displayName") or handle)
        path = str(terminal.get("worktreePath") or row.get("path") or "")
        if hours >= IDLE_HOURS and not clean_keep.covers(keep, path, title):
            found.append(IdleTerminal(handle, title, path, hours))
    return found


def missing_projects(binary: str, keep: tuple[str, ...] = ()) -> list[MissingProject]:
    """This computer's project folders that Orca still lists and the disk no longer has."""
    found = []
    for setup in orca_workspaces.project_setups(binary):
        path = str(setup.get("path") or "")
        if setup.get("hostId") != "local" or setup.get("setupState") != "ready" or not path \
                or os.path.exists(path) or clean_keep.covers(keep, path):
            continue
        found.append(MissingProject(str(setup.get("displayName") or path), path,
                                    f'orca project setup-delete --setup "{setup.get("id")}"'))
    return found


def close(binary: str, terminals: list[IdleTerminal]) -> None:
    for terminal in terminals:
        ok, said = orca_workspaces.close_terminal(binary, terminal.handle)
        terminal.verdict, terminal.reason = ("closed", "") if ok else ("refused", said)
