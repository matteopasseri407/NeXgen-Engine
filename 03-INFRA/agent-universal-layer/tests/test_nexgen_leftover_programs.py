"""Which programs left running `nexgen orca clean` closes: only those nobody can be waiting for.

The judged processes are pretend rows. The one real test starts its own hidden process,
left by a parent that ends at once, and only that tree is ever visible to the closing.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

import pytest

import test_nexgen_orca_clean
from nexgen_core import folder_users, leftover_programs, process_activity, process_table
from nexgen_core.cli import main
from nexgen_core.process_table import Entry
from nexgen_core.processes import no_window_kwargs

world = test_nexgen_orca_clean.world  # the fixture: real repositories, pretend Orca

NOW = 2_000_000_000.0
OLD = NOW - 7200
ROOT = Path(tempfile.gettempdir()) / "pretend" / "orca" / "workspaces" / "repo"
SPACE = str(ROOT / "demo")
TEMP = str(Path(tempfile.gettempdir()).resolve())
PROFILE = os.path.join(TEMP, "playwright_chromiumdev_profile-ab12")


def proc(pid: int, ppid: int, *argv: str, name: str = "node", created: float | None = OLD, **more) -> Entry:
    return Entry(pid, ppid, name, argv or (name,), created, more.pop("mine", True), more.pop("unit", ""))


def spaces(busy: str = "", silent: str = "") -> leftover_programs.Spaces:
    return leftover_programs.Spaces({SPACE: ("demo", busy)}, silent)


def judged(entries, paths=None, *, known=None, cpu=None, connected=(), windows=True, keep=()):
    paths = {e.pid: (SPACE,) for e in entries} if paths is None else paths
    samples = iter(cpu) if cpu else None

    def spent(pids):
        return next(samples) if samples else {pid: 1.0 for pid in pids}

    found = leftover_programs.find(entries, paths, lambda: known or spaces(), keep, now=NOW, windows=windows,
                                   own_pid=999, cpu=spent, sleep=lambda _s: None,
                                   connected=lambda pids: None if connected is None else set(connected))
    return {p.pid: (p.verdict, p.reason) for p in found}


ORPHAN = [proc(10, 5, "node", "server.js")]


def test_an_idle_orphan_born_in_a_workspace_can_be_closed():
    assert judged(ORPHAN)[10] == ("closable", "")


def test_a_living_parent_keeps_it():
    assert judged([proc(5, 1, "editor", name="editor", created=OLD - 10), *ORPHAN], {10: (SPACE,)}) == {}


def test_a_parent_number_given_to_a_younger_process_is_not_the_parent():
    later = proc(5, 1, "editor", name="editor", created=OLD + 100)

    assert judged([later, *ORPHAN], {10: (SPACE,)})[10][0] == "closable"


def test_a_process_older_than_the_one_wearing_its_parent_number_is_not_part_of_the_tree():
    older = proc(11, 10, "claude", name="claude", created=OLD - 500)

    assert judged([*ORPHAN, older], {10: (SPACE,)}) == {10: ("closable", "")}


@pytest.mark.parametrize("changes, reason", [
    ({"connected": [10]}, "something is connected to it"),
    ({"connected": None}, "its connections could not be read"),
    ({"cpu": [{10: 1.0}, {10: 3.0}]}, "it is working"),
    ({"cpu": [{10: 1.0}, {}]}, "its processor time could not be read"),
    ({"known": spaces(busy="a worker still has its terminal open in it")},
     "a worker still has its terminal open in it"),
    ({"known": spaces(silent="Orca did not answer")}, "Orca did not answer"),
])
def test_anything_in_doubt_keeps_it_with_the_reason(changes, reason):
    assert judged(ORPHAN, **changes)[10] == ("keep", reason)


def test_younger_than_an_hour_stays_also_when_only_a_child_is_young():
    assert judged([proc(10, 5, "node", created=NOW - 60)])[10] == ("keep", "started less than an hour ago")
    pair = [*ORPHAN, proc(11, 10, "node", created=NOW - 60)]
    assert judged(pair)[10] == ("keep", "started less than an hour ago")


@pytest.mark.parametrize("child", [
    proc(11, 10, "claude", name="claude"),
    proc(11, 10, "node", "C:/x/node_modules/@playwright/mcp/cli.js"),
    proc(11, 10, "python", "/srv/demo/.orca/bots/b/run.py", name="python"),
    proc(11, 10, "llama-server", name="llama-server"),
    proc(11, 10, "chrome", "https://example.org", name="chrome"),
    proc(11, 10, "orca", name="orca"),
    proc(11, 10, "node", mine=False),
])
def test_a_tree_holding_something_never_closed_stays_whole(child):
    verdict, reason = judged([*ORPHAN, child])[10]

    assert verdict == "keep" and reason.startswith("it holds something never closed here")


@pytest.mark.parametrize("entry, path", [
    (proc(10, 5, "node"), str(ROOT.parent) + "-old/repo/demo"),  # a name that only looks like a workspace
    (proc(10, 5, "node"), str(Path(TEMP) / "my-orca" / "workspaces-demo")),
    (proc(10, 5, "code", name="Code.exe"), SPACE),  # a person's editor opened on the folder
])
def test_a_program_that_is_not_a_workers_leftover_is_not_even_listed(entry, path):
    assert judged([entry], {10: (os.path.join(TEMP, "elsewhere", "Code.exe"), path)}) == {}


def test_a_program_built_inside_the_workspace_counts_whatever_its_name():
    built = proc(10, 5, "demo-server", name="demo-server.exe")

    assert judged([built], {10: (os.path.join(SPACE, "demo-server.exe"),)})[10][0] == "closable"


def test_a_workspace_already_removed_is_still_known_by_its_place():
    gone = os.path.join(str(ROOT), "gone")

    assert judged(ORPHAN, {10: (gone,)})[10][0] == "closable"


def test_a_headless_test_browser_with_a_temporary_profile_counts_and_a_real_profile_never(monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", TEMP)  # PROFILE was built before the suite moved its temp folder
    def browser(*words):
        return proc(10, 5, "chrome", *words, name="chrome")

    driven = ("--headless=new", "--remote-debugging-pipe")
    assert judged([browser(f"--user-data-dir={PROFILE}", *driven)], {})[10][0] == "closable"
    assert judged([browser("--user-data-dir=/srv/demo/.config/chrome", *driven)], {}) == {}
    assert judged([browser(*driven)], {}) == {}
    assert judged([browser(f"--user-data-dir={PROFILE}", "--remote-debugging-pipe")], {}) == {}  # it has a window


def test_on_linux_a_service_is_its_managers_and_an_adopted_process_is_an_orphan():
    adopter = proc(5, 1, "systemd", name="systemd")

    assert judged([adopter, *ORPHAN], {10: (SPACE,)}, windows=False)[10][0] == "closable"
    service = [proc(10, 1, "node", unit="demo.service")]
    assert judged(service, windows=False) == {}


def test_the_keep_list_and_this_commands_own_parents_stay():
    assert judged(ORPHAN, keep=("server.js",))[10][0] == "keep"
    assert judged([proc(999, 10, "python", name="python"), *ORPHAN]) == {}


def test_closing_does_not_signal_a_number_given_to_another_process(monkeypatch):
    sent: list[int] = []
    monkeypatch.setattr(leftover_programs.orphan_helpers, "signal_process", lambda pid, force: sent.append(pid))
    listed = leftover_programs.Program(10, "node", 120, 1, OLD, verdict="closable")

    leftover_programs.close([listed], processes=lambda: [proc(10, 1, "other", created=NOW)])

    assert sent == []


def _world_orphan(world, monkeypatch, space: Path, connected=()):
    entry = proc(424242, 1, "node", "server.js", created=time.time() - 7200, unit="")
    monkeypatch.setattr(process_table, "running", lambda: [entry])
    monkeypatch.setattr(folder_users, "running", lambda: [folder_users.Process(424242, "node", (str(space),))])
    monkeypatch.setattr(process_activity, "cpu_seconds", lambda pids: {pid: 1.0 for pid in pids})
    monkeypatch.setattr(process_activity, "connected", lambda pids: set(connected))
    monkeypatch.setattr(leftover_programs, "SAMPLE_SECONDS", 0)
    sent: list[int] = []

    def send(pid, force):
        sent.append(pid)
        monkeypatch.setattr(process_table, "running", lambda: [])

    monkeypatch.setattr(leftover_programs.orphan_helpers, "signal_process", send)
    return sent


def _clean(capsys, *argv):
    code = main(["orca", "clean", *argv])
    return code, capsys.readouterr().out


def test_the_command_lists_without_apply_and_closes_with_it(world, capsys, monkeypatch):
    sent = _world_orphan(world, monkeypatch, world.workspace("demo"))

    code, out = _clean(capsys, "--json")
    assert code == 0 and [p["verdict"] for p in json.loads(out)["programs"]] == ["closable"] and sent == []

    code, out = _clean(capsys, "--apply", "--json")
    assert code == 0 and [p["verdict"] for p in json.loads(out)["programs"]] == ["closed"] and sent == [424242]


def test_a_worker_in_the_workspace_keeps_its_programs(world, capsys, monkeypatch):
    demo = world.workspace("demo")
    sent = _world_orphan(world, monkeypatch, demo)
    world.set(terminals=[{"worktreeId": world.answers["worktrees"][-1]["worktreeId"], "agentIdentity": "codex"}])

    _code, out = _clean(capsys, "--apply", "--json")

    assert [p["reason"] for p in json.loads(out)["programs"]] == ["an agent is open in it"] and sent == []


def test_unattended_is_silent_and_exits_1_when_all_is_well(world, capsys, monkeypatch):
    _world_orphan(world, monkeypatch, world.workspace("demo"))

    assert _clean(capsys, "--apply", "--unattended") == (1, "")


def test_unattended_exits_0_and_says_what_would_not_close(world, capsys, monkeypatch):
    demo = world.workspace("demo")
    _world_orphan(world, monkeypatch, demo)
    monkeypatch.setattr(leftover_programs.orphan_helpers, "signal_process", lambda pid, force: None)
    monkeypatch.setattr(leftover_programs.orphan_helpers, "GENTLE_SECONDS", 0)
    world.set(refuse=["demo"])

    code, out = _clean(capsys, "--apply", "--unattended")

    assert code == 0 and "424242" in out


def test_unattended_needs_apply(world, capsys):
    code, _out = _clean(capsys, "--unattended")

    assert code == 2


@pytest.mark.skipif(sys.platform not in ("win32", "linux"), reason="live reading is proven on Windows and Linux")
def test_a_real_orphan_of_this_test_is_seen_idle_and_closed(tmp_path):
    folder = tmp_path / "orca" / "workspaces" / "repo" / "demo"
    folder.mkdir(parents=True)
    sleeper = "[sys.executable, '-c', 'import time; time.sleep(120)']"
    starter = (f"import subprocess, sys; print(subprocess.Popen({sleeper}, stdin=-3, stdout=-3, stderr=-3, "
               "creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).pid)")
    pid = int(subprocess.run([sys.executable, "-c", starter], cwd=folder, capture_output=True, text=True,
                             check=True, timeout=30, **no_window_kwargs()).stdout)
    mine: set[int] = {pid}

    def visible():
        rows = process_table.running()
        for row in sorted(rows, key=lambda r: r.created or 0):
            if row.ppid in mine:
                mine.add(row.pid)
        return [r for r in rows if r.pid in mine]

    try:
        time.sleep(1)
        # Who adopts an orphan and which systemd unit it lands in depend on the host (a CI runner is itself a
        # service, whose processes are rightly left alone). Both rules are proven above, on pretend rows.
        entries = [replace(e, ppid=1, unit="") if e.pid == pid and os.name != "nt" else e for e in visible()]
        paths = {p.pid: p.paths for p in folder_users.running() if p.pid in mine}
        found = leftover_programs.find(entries, paths, lambda: leftover_programs.Spaces({str(folder): ("demo", "")}),
                                       now=time.time() + 7200)
        assert [p.verdict for p in found if p.pid == pid] == ["closable"], found

        leftover_programs.close(found, processes=visible)

        assert [p.verdict for p in found if p.pid == pid][0] in ("closed", "forced")
    finally:
        for left in visible():
            leftover_programs.orphan_helpers.signal_process(left.pid, True)
