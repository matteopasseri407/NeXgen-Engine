"""Programs a finished worker left running: demos, test servers, browsers with no window.

nexgen: one-job reason="judge which programs left running nobody can be waiting for, and close them"
One job. A tree of processes can be closed only when all of this holds: its top was born in an
Orca workspace (program, working directory or script inside it) or is a headless browser with a
temporary test profile; who started it is over; everything in it has run for an hour; it used
next to no processor time over a few seconds; nothing is connected to it; no worker or agent is
in its workspace; and it holds nothing that is never closed (an agent CLI, Orca, a bot, an MCP
server, a model server, a browser with a window, the keep list). Whatever cannot be read keeps
it, with the reason. Closing is `orphan_helpers.close`: each process is checked again by number
and start time, asked to end, then forced.
"""
from __future__ import annotations

import os
import re
import tempfile
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from nexgen_core import clean_keep, orca_workspaces, orphan_helpers, process_activity
from nexgen_core.i18n import t
from nexgen_core.process_table import Entry

MIN_AGE_SECONDS = 3600
SAMPLE_SECONDS = 5.0
#: Processor seconds a whole tree may use during the sample and still count as idle.
IDLE_CPU_SECONDS = 0.25

#: What a worker starts by name; a program built inside the workspace counts whatever its name.
PROGRAMS = re.compile(rf"{orphan_helpers.RUNNERS.pattern}|{orphan_helpers.BROWSERS.pattern}|^(esbuild|git)$")
NEVER_IN_A_TREE = re.compile(r"[/\\]mcp\b|mcp[-_]|[-_]mcp\b", re.IGNORECASE)
#: A place that protects a person's programs and live work, not those of a worker that already delivered.
BOT_PLACE = re.compile(r"[/\\]\.orca[/\\]bots\b", re.IGNORECASE)
PROFILE = re.compile(r"""--user-data-dir=(?:"([^"]+)"|(.+?))(?=["']?(?:\s+--|\s*$))""")
#: A workspace by its place, so one Orca no longer lists is still known.
PLACE = re.compile(r"^(.*/orca/workspaces/[^/]+/([^/]+))(?:/|$)", re.IGNORECASE)


@dataclass(frozen=True)
class Spaces:
    """`folders`: workspace path -> (name, why somebody is in it). `silent`: why nobody can say."""

    folders: dict[str, tuple[str, str]] = field(default_factory=dict)
    silent: str = ""


@dataclass
class Program:
    pid: int
    name: str
    minutes: int
    processes: int
    created: float | None
    space: str = ""
    verdict: str = "keep"  #: `keep` or `closable`, then `closed`, `forced` or `still running`
    reason: str = ""

    def to_dict(self) -> dict:
        return {key: value for key, value in asdict(self).items() if key != "created"}


def spaces_of(binary: str | None) -> Spaces:
    """The workspaces a program can be born in, and who is inside each, from Orca."""
    if binary is None:
        return Spaces(silent=t("Orca is not here to say who is in it"))
    try:
        inside = orca_workspaces.occupancy(binary, orca_workspaces.open_workers(binary))
        rows = orca_workspaces.workspaces(binary)
    except orca_workspaces.OrcaSilent as exc:
        return Spaces(silent=str(exc))
    return Spaces({str(row["path"]): (str(row.get("displayName") or row["path"]), inside.reason(row))
                   for row in rows if row.get("path") and row.get("workspaceKind") == "git"
                   and row.get("hostId") == "local" and not row.get("isMainWorktree") and not row.get("botHome")})


def _plain(path: str) -> str:
    text = os.path.realpath(path).replace("\\", "/").rstrip("/")
    return text.casefold() if os.name == "nt" else text


def _space(path: str, spaces: Spaces) -> tuple[str, str] | None:
    """(name, why it keeps) of the workspace this path is in, or None."""
    here = _plain(path)
    listed = [(root, value) for root, value in ((_plain(p), v) for p, v in spaces.folders.items())
              if here == root or here.startswith(root + "/")]
    if listed:
        name, busy = max(listed, key=lambda item: len(item[0]))[1]
        return name, spaces.silent or busy
    place = PLACE.match(here)
    return (place.group(2), spaces.silent) if place else None


def temp_profile(words: tuple[str, ...], temp: str | None = None) -> bool:
    """A headless browser something drives, whose profile is a throwaway one in the temporary folder."""
    line = " ".join(words)
    program = orphan_helpers._program(words[0]) if words else ""
    found = PROFILE.search(line)
    if not found or not orphan_helpers.DRIVEN.search(line) or ("--headless" not in line and "headless" not in program):
        return False
    return _plain(found.group(1) or found.group(2)).startswith(_plain(temp or tempfile.gettempdir()) + "/")


def _born_here(top: Entry, used: tuple[str, ...], spaces: Spaces) -> bool:
    names = orphan_helpers._names(top)
    if any(orphan_helpers.BROWSERS.match(name) for name in names) and temp_profile(top.argv):
        return True
    if any(PROGRAMS.match(name) for name in names):
        return any(_space(path, spaces) for path in used)
    built = used[0] if used else ""  # the program itself comes first
    return os.path.basename(built).casefold() == os.path.basename(top.name).casefold() and bool(_space(built, spaces))


def _protected(members: list[Entry], used: process_activity.Paths, keep: tuple[str, ...], places: bool = True) -> str:
    """The name of the first process in the tree that nothing may end, or an empty string."""
    for member in members:
        line = " ".join(member.argv)
        browser = orphan_helpers._is_browser(member)
        headed = browser and "--headless" not in line and "--type=" not in line \
            and "headless" not in orphan_helpers._program(member.name)
        if (not member.mine or headed or orphan_helpers._is_orca(member) or orphan_helpers._owns_a_session(member)
                or orphan_helpers.NEVER.search(line) or orphan_helpers.HELPERS.search(line)
                or NEVER_IN_A_TREE.search(line)
                or (places and BOT_PLACE.search(line)) or clean_keep.covers(keep, line, *used.get(member.pid, ()))):
            return f"{orphan_helpers._program(member.name)} (pid {member.pid})"
    return ""


def _standing_reason(members, used, spaces: Spaces, keep, now: float) -> tuple[str, str]:
    """(workspace name, why the tree stays) as far as it can be told without watching it."""
    paths = [path for member in members for path in used.get(member.pid, ())]
    found = [place for place in (_space(path, spaces) for path in paths) if place]
    name = found[0][0] if found else ""
    held = _protected(members, used, keep)
    if held:
        return name, t("it holds something never closed here: {name}", name=held)
    busy = next((why for _name, why in found if why), "")
    if busy:
        return name, busy
    if any(member.created is None for member in members):
        return name, t("its start time could not be read")
    if now - max(member.created for member in members) < MIN_AGE_SECONDS:
        return name, t("started less than an hour ago")
    return name, ""


def _watch(waiting: list[tuple[Program, list[int]]], cpu, connected, sleep) -> None:
    """The two checks that take time, over all the candidate trees at once."""
    everyone = [pid for _program, pids in waiting for pid in pids]
    before = cpu(everyone)
    sleep(SAMPLE_SECONDS)
    after, links = cpu(everyone), connected(everyone)
    for program, pids in waiting:
        if links is None:
            program.reason = t("its connections could not be read")
        elif links & set(pids):
            program.reason = t("something is connected to it")
        elif any(pid not in before or pid not in after for pid in pids):
            program.reason = t("its processor time could not be read")
        elif sum(after[pid] - before[pid] for pid in pids) > IDLE_CPU_SECONDS:
            program.reason = t("it is working")
        else:
            program.verdict = "closable"


def _own_line(by_pid: dict[int, Entry], own_pid: int) -> set[int]:
    found, at = set(), own_pid
    while at in by_pid and at not in found:
        found.add(at)
        at = by_pid[at].ppid
    return found


def find(entries: list[Entry], used: process_activity.Paths, spaces: Callable[[], Spaces],
         keep: tuple[str, ...] = (), *, now: float | None = None, windows: bool | None = None,
         own_pid: int | None = None, cpu=None, connected=None, sleep=time.sleep) -> list[Program]:
    """Every program left running, closable or kept with the reason. Reads only."""
    now = time.time() if now is None else now
    windows = os.name == "nt" if windows is None else windows
    by_pid = {e.pid: e for e in entries}
    ours = _own_line(by_pid, os.getpid() if own_pid is None else own_pid)
    tops = [e for e in entries
            if e.mine and e.pid not in ours and not orphan_helpers._unit_of_its_own(e)
            and not orphan_helpers._is_orca(e) and (not orphan_helpers.is_helper(e) or temp_profile(e.argv))
            and orphan_helpers.parent_gone(e, by_pid.get(e.ppid), windows)]
    if not tops:
        return []
    known, found, waiting = spaces(), [], []
    for top in sorted(tops, key=lambda e: e.pid):
        if not _born_here(top, used.get(top.pid, ()), known):
            continue
        members = orphan_helpers.tree(top, entries, spare=lambda _child, _keep: False)
        if ours & {m.pid for m in members}:
            continue
        name, reason = _standing_reason(members, used, known, keep, now)
        program = Program(top.pid, orphan_helpers._program(top.name) or "?",
                          int((now - top.created) // 60) if top.created else 0, len(members), top.created,
                          name, reason=reason)
        found.append(program)
        if not reason:
            waiting.append((program, [m.pid for m in members]))
    if waiting:
        _watch(waiting, cpu or process_activity.cpu_seconds, connected or process_activity.connected, sleep)
    return found


def close(programs: list[Program], keep: tuple[str, ...] = (), *,
          processes: Callable[[], list[Entry]] | None = None) -> None:
    """End each closable tree and set its verdict to what happened."""
    chosen = [p for p in programs if p.verdict == "closable"]
    asked = [orphan_helpers.Orphan(p.pid, p.name, "", p.minutes, p.created) for p in chosen]
    orphan_helpers.close(asked, keep, processes=processes or (lambda: process_activity.view()[0]),
                         wait=orphan_helpers.GENTLE_SECONDS)
    for program, done in zip(chosen, asked):
        program.verdict = done.verdict
