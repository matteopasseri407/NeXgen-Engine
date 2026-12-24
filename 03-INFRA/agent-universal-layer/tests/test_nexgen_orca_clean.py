"""Who is still inside each Orca workspace, which is what keeps the programs born in it.

The repositories are real git ones under the test's own directory. Orca is pretend: an
executable on the test's PATH that answers like the public commands and records each
call. No test reaches the real Orca. Removing finished workspaces is Orca's own cleanup.
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from nexgen_core import folder_users, i18n, leftover_programs, process_table
from nexgen_core.cli import main
from nexgen_core.processes import no_window_kwargs

FAKE = '''\
import json, os, subprocess, sys
scenario = json.load(open(os.environ["FAKE_ORCA_SCENARIO"], encoding="utf-8"))
args = sys.argv[1:]
with open(scenario["log"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")
def ok(result):
    print(json.dumps({"ok": True, "result": result}))
    sys.exit(0)
def value(flag):
    return args[args.index(flag) + 1] if flag in args else None
assert value("--environment") == "local"
if scenario.get("silent") == args[0]:
    sys.exit(1)
here = [w for w in scenario["worktrees"] if w["path"] == "" or os.path.isdir(w["path"])]
if args[:2] == ["worktree", "ps"]:
    ok({"worktrees": here, "truncated": scenario.get("truncated", False)})
if args[:2] == ["terminal", "list"]:
    ok({"terminals": scenario.get("terminals", []), "truncated": False})
if args[:2] == ["terminal", "close"]:
    ok({"closed": True})
if args[:2] == ["project", "setups"]:
    ok({"setups": scenario.get("setups", [])})
if args[:2] == ["orchestration", "run-list"]:
    ok({"runs": [{"id": run} for run in scenario.get("runs", {})]})
if args[:2] == ["orchestration", "worker-list"]:
    assert "--full" in args  # only the full rows name a worker's chat session and who took over a terminal
    if value("--run"):
        ok({"workers": scenario["runs"][value("--run")], "scope": {"source": "flag"}})
    pages = scenario.get("worker_pages", [[]])
    at = int(value("--cursor") or 0)
    result = {"workers": pages[at], "scope": {"source": scenario.get("scope", "all")}}
    more = at + 1 < len(pages)
    result["page"] = {"hasMore": more or scenario.get("lost_cursor", False), "nextCursor": str(at + 1) if more else None}
    ok(result)
sys.exit(2)
'''


def _git(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(folder), "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
                          capture_output=True, text=True, check=True, **no_window_kwargs())
    return done.stdout.strip()


def _commit(folder: Path, name: str, text: str | None = None) -> None:
    (folder / name).write_text(text or name, encoding="utf-8")
    _git(folder, "add", name)
    _git(folder, "commit", "-q", "-m", f"add {name}")


def worker(workspace: str, terminal: str | None = "released", dispatch: str = "ctx_1", **more) -> dict:
    """One row of `worker-list --full`, with the fields read from Orca 1.4.295.

    `session` names the chat the worker ran in; `released_at` is Orca's UTC time to the second;
    `earlier` lists the dispatches whose terminal this one took over. A `terminal` of None is
    such an earlier dispatch: Orca leaves it no terminal and no resource of its own.
    """
    live = terminal not in ("released", None)
    resource = None if terminal is None else {
        "endpointIncarnation": f"structured:{more.get('session', 'nobody')}",
        "releaseCompletedAt": None if live else more.get("released_at", RELEASED_AT),
        "priorOwnerDispatchIds": more.get("earlier", [])}
    return {"dispatchId": dispatch, "workerState": "ready" if live else "succeeded", "terminalState": terminal,
            "resource": resource,
            "projection": {"workspace": {"id": workspace}, "liveness": {"verdict": "live" if live else "exited"},
                           "resource": {"state": {None: "transferred", "released": "released"}.get(terminal, "owned")}}}


RELEASED_AT = "2026-12-08 01:23:57"
RELEASED_MS = int(datetime.fromisoformat(f"{RELEASED_AT}+00:00").timestamp()) * 1000


def chat(session: str, **more) -> dict:
    """A finished worker's entry in the `agents` of `worktree ps`: listed, done, with no process behind it."""
    return {"orcaSessionId": session, "agentType": "claude", "state": "done", "mainAgent": {"state": "done"},
            "children": [], "subagentObservation": "unverifiable", "updatedAt": RELEASED_MS - 115_000,
            "stateStartedAt": RELEASED_MS - 115_000, **more}


class World:
    """A repository with an `origin`, its main checkout, and the workspaces a test adds to it."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path
        self.main = tmp_path / "main"
        origin = tmp_path / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True, **no_window_kwargs())
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.main)], check=True, **no_window_kwargs())
        (self.main / ".gitignore").write_text(".env\n__pycache__/\n", encoding="utf-8")
        _git(self.main, "add", ".gitignore")
        _commit(self.main, "first")
        _git(self.main, "remote", "add", "origin", str(origin))
        _git(self.main, "push", "-q", "origin", "main", "main:developer")
        _git(self.main, "fetch", "-q", "origin")
        self.processes: list[folder_users.Process] = []
        self.scenario = tmp_path / "scenario.json"
        self.log = tmp_path / "calls.log"
        self.answers: dict = {"log": str(self.log), "main": str(self.main), "worktrees": []}
        self.row("main", self.main, isMainWorktree=True)

    def row(self, name: str, path: Path | str, **extra) -> dict:
        spelled = Path(path).as_posix() if path else ""
        row = {"worktreeId": f"repo::{spelled}", "path": spelled, "displayName": name, "workspaceKind": "git",
               "hostId": "local", "isMainWorktree": False, "branch": f"refs/heads/{name}", "agents": [], **extra}
        self.answers["worktrees"].append(row)
        self.save()
        return row

    def workspace(self, name: str, **extra) -> Path:
        path = self.root / "spaces" / name
        _git(self.main, "worktree", "add", "-q", "-b", name, str(path), "origin/developer")
        self.row(name, path, **extra)
        return path

    def set(self, **answers) -> None:
        self.answers.update(answers)
        self.save()

    def save(self) -> None:
        self.scenario.write_text(json.dumps(self.answers), encoding="utf-8")

    def calls(self, *verb: str) -> list[list[str]]:
        calls = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()] \
            if self.log.exists() else []
        return [c for c in calls if c[:len(verb)] == list(verb)]


@pytest.fixture
def world(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = tmp_path / "fake_orca.py"
    script.write_text(FAKE, encoding="utf-8")
    if sys.platform == "win32":
        launcher = bin_dir / "orca.cmd"
        launcher.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        launcher = bin_dir / "orca"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        launcher.chmod(launcher.stat().st_mode | stat.S_IEXEC)
    # The variable an Orca terminal exports would win over the PATH: it must name the pretend one.
    monkeypatch.setenv("ORCA_CLI_COMMAND", str(launcher))
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    made = World(tmp_path)
    made.binary = str(launcher)
    # No test looks at the real processes of the computer: each one sets its own pretend ones.
    monkeypatch.setattr(folder_users, "running", lambda: list(made.processes))
    monkeypatch.setattr(process_table, "running", lambda: [])  # nothing real can ever be signalled
    monkeypatch.setenv("FAKE_ORCA_SCENARIO", str(made.scenario))
    i18n.set_language("en")
    yield made
    i18n.set_language(None)


def _clean(capsys, *argv: str) -> tuple[int, dict]:
    code = main(["orca", "clean", "--json", *argv])
    return code, json.loads(capsys.readouterr().out)


def _why(world) -> dict[str, str]:
    """Why each workspace's programs are kept, by name; empty when nobody is inside it."""
    spaces = leftover_programs.spaces_of(world.binary)
    return {name: spaces.silent or why for name, why in spaces.folders.values()}


def test_somebody_inside_keeps_the_workspace(world):
    """A worker's terminal, an agent Orca shows only as a chat, an agent in a terminal; a plain shell does not."""
    world.workspace("working")
    world.workspace("chat", agents=[{"state": "done", "agentType": "claude"}])
    world.workspace("terminal")
    world.workspace("shell")
    world.workspace("finished")
    ids = {w["displayName"]: w["worktreeId"] for w in world.answers["worktrees"]}
    world.set(
        worker_pages=[[worker(ids["finished"])], [worker(ids["working"], "reclaimable", dispatch="ctx_2")]],
        terminals=[{"worktreeId": ids["terminal"], "agentIdentity": "codex"}, {"worktreeId": ids["shell"]}])

    found = _why(world)

    assert found["working"] == "a worker still has its terminal open in it"
    assert found["chat"] == "an agent is open in it"
    assert found["terminal"] == "an agent is open in it"
    assert found["shell"] == "" and found["finished"] == ""
    assert "main" not in found  # the main workspace is never a place to close programs from


def test_a_finished_workers_chat_still_listed_keeps_nothing(world):
    """Two tasks in one chat: the first dispatch has no terminal left, the second took it over and was released."""
    world.workspace("finished", agents=[chat("s1")], status="inactive", liveTerminalCount=0)
    workspace = world.answers["worktrees"][-1]["worktreeId"]
    world.set(worker_pages=[[worker(workspace, session="s1", dispatch="ctx_2", earlier=["ctx_1"])],
                            [worker(workspace, None, dispatch="ctx_1")]])

    assert _why(world)["finished"] == ""


OPEN = "an agent is open in it"


@pytest.mark.parametrize("entry, reason", [
    ({"state": "working", "mainAgent": {"state": "working"}}, OPEN),
    ({"state": "waiting"}, OPEN),
    ({"mainAgent": {"state": "working"}}, OPEN),
    ({"structuredHostOwned": True, "subagentObservation": "live"}, OPEN),  # done, waiting for the next message
    ({"hasLivePty": True}, OPEN),  # an agent in a terminal
    ({"children": [{"state": "working"}]}, OPEN),
    ({"orcaSessionId": "a-persons-own-chat"}, OPEN),
    ({"updatedAt": None}, OPEN),
    ({"updatedAt": RELEASED_MS + 60_000}, "somebody used a finished worker's chat after Orca released it"),
])
def test_a_chat_that_may_not_be_over_keeps_the_workspace(world, entry, reason):
    world.workspace("kept", agents=[{**chat("s1"), **entry}])
    world.set(worker_pages=[[worker(world.answers["worktrees"][-1]["worktreeId"], session="s1")]])

    assert _why(world)["kept"] == reason


def test_a_chat_with_a_dispatch_still_running_elsewhere_keeps_its_workspace(world):
    world.workspace("kept", agents=[chat("s1")])
    workspace = world.answers["worktrees"][-1]["worktreeId"]
    world.set(worker_pages=[[worker(workspace, session="s1"),
                             worker("repo::elsewhere", "active", dispatch="ctx_2", session="s1")]])

    assert _why(world)["kept"] == OPEN


def test_an_earlier_dispatch_nobody_took_over_still_holds_and_so_does_the_workspace_on_screen(world):
    world.workspace("orphan")
    world.workspace("on-screen", isActive=True)
    world.set(worker_pages=[[worker(world.answers["worktrees"][-2]["worktreeId"], None)]])

    found = _why(world)

    assert found["orphan"] == "a worker still has its terminal open in it"
    assert found["on-screen"] == "it is the workspace open in Orca right now"


def test_from_a_coordinators_terminal_every_run_is_asked(world):
    world.workspace("other-runs-worker")
    worktree_id = world.answers["worktrees"][-1]["worktreeId"]
    world.set(scope="bound", runs={"run_a": [], "run_b": [worker(worktree_id, "active")]})

    assert _why(world)["other-runs-worker"] == "a worker still has its terminal open in it"


@pytest.mark.parametrize("trouble", [{"silent": "orchestration"}, {"silent": "terminal"}, {"truncated": True},
                                     {"lost_cursor": True}, {"worker_pages": [[{"terminalState": "released"}]]}])
def test_a_partial_answer_from_orca_calls_no_workspace_empty(world, trouble):
    world.workspace("done")
    world.set(**trouble)

    spaces = leftover_programs.spaces_of(world.binary)

    assert spaces.silent and not spaces.folders
