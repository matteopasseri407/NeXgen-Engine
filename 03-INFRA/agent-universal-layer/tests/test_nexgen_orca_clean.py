"""`nexgen orca clean` removes a workspace only when nothing in it can be lost.

The repositories are real git ones under the test's own directory. Orca is pretend: an
executable on the test's PATH that answers like the public commands and records each
call. Its `worktree rm` removes the scratch worktree with git, never forced. No test
reaches the real Orca.
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

from nexgen_core import folder_users, i18n, orca_clean, process_table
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
went = '"rm"' in open(scenario["log"], encoding="utf-8").read()
if scenario.get("silent") == args[0] or (went and scenario.get("silent_after_rm") == args[0]):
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
if args[:2] == ["worktree", "rm"]:
    wanted = value("--worktree")[len("id:"):]
    path = wanted.split("::", 1)[1]
    if os.path.basename(path) in scenario.get("refuse", []):
        print(json.dumps({"ok": False, "error": {"message": "a terminal did not stop"}}))
        sys.exit(1)
    done = subprocess.run(["git", "-C", scenario["main"], "worktree", "remove", path], capture_output=True,
                          creationflags=0x08000000 if os.name == "nt" else 0)
    if os.path.basename(path) in scenario.get("taken", []):  # Orca's own cleanup was already removing it
        print(json.dumps({"ok": False, "error": {"message": "the workspace is already being removed"}}))
        sys.exit(1)
    if done.returncode:
        sys.exit(1)
    ok({"removed": True})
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

    def removed(self) -> list[str]:
        return [c[c.index("--worktree") + 1].rsplit("/", 1)[-1] for c in self.calls("worktree", "rm")]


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


def _by_name(answer: dict) -> dict[str, tuple[str, str]]:
    return {w["name"]: (w["verdict"], w["reason"]) for w in answer["workspaces"]}


def test_without_apply_it_only_lists_with_the_proof_and_removes_nothing(world, capsys):
    done = world.workspace("done")

    code, answer = _clean(capsys)

    assert code == 0 and answer["changed"] is False
    assert _by_name(answer)["done"] == ("removable", "its head is already in origin/developer")
    assert _by_name(answer)["main"] == ("keep", "the main workspace, never removed here")
    assert done.is_dir() and world.removed() == []


def test_apply_removes_the_safe_one_without_force_and_keeps_its_branch(world, capsys):
    done = world.workspace("done")

    code, answer = _clean(capsys, "--apply")

    assert code == 0 and answer["changed"] is True
    assert _by_name(answer)["done"][0] == "removed"
    assert not done.exists() and world.main.is_dir()
    assert world.removed() == ["done"]
    rm = world.calls("worktree", "rm")[0]
    assert "--force" not in rm and "--delete-branch" not in rm
    assert _git(world.main, "branch", "--list", "done")
    assert world.calls("terminal", "close") == []


def test_apply_with_dry_run_only_looks(world, capsys):
    done = world.workspace("done")

    code, answer = _clean(capsys, "--apply", "--dry-run")

    assert code == 0 and answer["applied"] is False and done.is_dir() and world.removed() == []


def test_a_commit_already_in_developer_as_a_patch_is_proof_enough(world, capsys):
    picked = world.workspace("picked")
    _commit(picked, "change")
    _commit(world.main, "elsewhere")
    _git(world.main, "cherry-pick", "picked")
    _git(world.main, "push", "-q", "origin", "main:developer")

    _code, answer = _clean(capsys)

    assert _by_name(answer)["picked"] == ("removable", "every commit is already in origin/developer as a patch")


def test_each_thing_that_could_be_lost_keeps_the_workspace_with_its_reason(world, capsys):
    _commit(world.workspace("unmerged"), "only-here")
    (world.workspace("dirty") / "new-file").write_text("x", encoding="utf-8")
    (world.workspace("secretive") / ".env").write_text("x", encoding="utf-8")
    cache = world.workspace("cached") / "__pycache__"
    cache.mkdir()
    (cache / "a.pyc").write_text("x", encoding="utf-8")
    world.workspace("pinned", isPinned=True)
    world.workspace("remote", hostId="runtime:abc")
    world.row("bot-home", world.root, workspaceKind="folder-workspace")

    _code, answer = _clean(capsys, "--apply")

    found = _by_name(answer)
    assert found["unmerged"] == ("keep", "1 commit(s) are not in origin/developer")
    assert found["dirty"] == ("keep", "1 file(s) not committed")
    assert found["secretive"] == ("keep", "ignored files would be lost: .env")
    assert found["pinned"] == ("keep", "it is pinned")
    assert found["remote"] == ("keep", "it lives on another computer: run this there")
    assert found["bot-home"] == ("keep", "a folder workspace, never removed here")
    assert found["cached"][0] == "removed"
    assert world.removed() == ["cached"]


def test_somebody_inside_keeps_the_workspace(world, capsys):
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

    _code, answer = _clean(capsys)

    found = _by_name(answer)
    assert found["working"] == ("keep", "a worker still has its terminal open in it")
    assert found["chat"] == ("keep", "an agent is open in it")
    assert found["terminal"] == ("keep", "an agent is open in it")
    assert found["shell"][0] == "removable" and found["finished"][0] == "removable"
    assert [w["shells"] for w in answer["workspaces"] if w["name"] == "shell"] == [1]


def test_a_finished_workers_chat_still_listed_keeps_nothing(world, capsys):
    """Two tasks in one chat: the first dispatch has no terminal left, the second took it over and was released."""
    world.workspace("finished", agents=[chat("s1")], status="inactive", liveTerminalCount=0)
    workspace = world.answers["worktrees"][-1]["worktreeId"]
    world.set(worker_pages=[[worker(workspace, session="s1", dispatch="ctx_2", earlier=["ctx_1"])],
                            [worker(workspace, None, dispatch="ctx_1")]])

    _code, answer = _clean(capsys)

    assert _by_name(answer)["finished"] == ("removable", "its head is already in origin/developer")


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
def test_a_chat_that_may_not_be_over_keeps_the_workspace(world, capsys, entry, reason):
    world.workspace("kept", agents=[{**chat("s1"), **entry}])
    world.set(worker_pages=[[worker(world.answers["worktrees"][-1]["worktreeId"], session="s1")]])

    _code, answer = _clean(capsys)

    assert _by_name(answer)["kept"] == ("keep", reason)


def test_a_chat_with_a_dispatch_still_running_elsewhere_keeps_its_workspace(world, capsys):
    world.workspace("kept", agents=[chat("s1")])
    workspace = world.answers["worktrees"][-1]["worktreeId"]
    world.set(worker_pages=[[worker(workspace, session="s1"),
                             worker("repo::elsewhere", "active", dispatch="ctx_2", session="s1")]])

    _code, answer = _clean(capsys)

    assert _by_name(answer)["kept"] == ("keep", OPEN)


def test_an_earlier_dispatch_nobody_took_over_still_holds_and_so_does_the_workspace_on_screen(world, capsys):
    world.workspace("orphan")
    world.workspace("on-screen", isActive=True)
    world.set(worker_pages=[[worker(world.answers["worktrees"][-2]["worktreeId"], None)]])

    _code, answer = _clean(capsys)

    assert _by_name(answer)["orphan"] == ("keep", "a worker still has its terminal open in it")
    assert _by_name(answer)["on-screen"] == ("keep", "it is the workspace open in Orca right now")


def test_a_branch_rebuilt_as_one_commit_is_known_by_its_identical_content(world, capsys):
    rebuilt = world.workspace("rebuilt")
    _commit(rebuilt, "one")
    _commit(rebuilt, "two")
    _git(world.main, "merge", "-q", "--squash", "rebuilt")
    _git(world.main, "commit", "-q", "-m", "one and two as one")
    _commit(world.main, "later")
    _git(world.main, "push", "-q", "origin", "main:developer")
    squashed = _git(world.main, "rev-parse", "HEAD~1")[:8]

    _code, answer = _clean(capsys)

    assert _by_name(answer)["rebuilt"] == (
        "removable", f"its content is identical to commit {squashed} of origin/developer")


def test_going_back_to_an_older_state_is_not_content_already_there(world, capsys):
    _commit(world.main, "feature")
    _git(world.main, "push", "-q", "origin", "main:developer")
    _git(world.main, "fetch", "-q", "origin")
    undone = world.workspace("undone")
    _git(undone, "revert", "--no-edit", "HEAD")

    _code, answer = _clean(capsys)

    assert _by_name(answer)["undone"] == ("keep", "1 commit(s) are not in origin/developer")


def test_a_process_using_the_folder_keeps_the_workspace_and_is_named(world, capsys):
    """The environment's python, a shell sitting in the folder; a process elsewhere keeps nothing."""
    busy = world.workspace("busy")
    shell = world.workspace("shell")
    world.workspace("free")
    elsewhere = str(world.root / "spaces" / "free-not-really")
    world.processes = [
        folder_users.Process(41, "python.exe", (str(busy / ".venv" / "Scripts" / "python.exe"),)),
        folder_users.Process(42, "pwsh.exe", (str(world.root / "pwsh.exe"), str(shell))),
        folder_users.Process(43, "other", (elsewhere,)),
    ]

    _code, answer = _clean(capsys, "--apply")

    found = _by_name(answer)
    assert found["busy"] == ("keep", "running processes use its folder: python.exe (pid 41)")
    assert found["shell"] == ("keep", "running processes use its folder: pwsh.exe (pid 42)")
    assert found["free"][0] == "removed"
    assert world.removed() == ["free"] and busy.is_dir() and shell.is_dir()


def test_a_process_that_appears_after_the_listing_still_stops_the_removal(world, capsys, monkeypatch):
    late = world.workspace("late")
    looks: list[int] = []

    def running():
        looks.append(1)
        return [] if len(looks) < 3 else [folder_users.Process(7, "node", (str(late),))]

    monkeypatch.setattr(folder_users, "running", running)

    _code, answer = _clean(capsys, "--apply")

    assert _by_name(answer)["late"] == ("keep", "running processes use its folder: node (pid 7)")
    assert late.is_dir() and world.removed() == []


def test_when_the_processes_cannot_be_listed_nothing_is_removed(world, capsys, monkeypatch):
    done = world.workspace("done")

    def unreadable():
        raise folder_users.Unreadable("no list here")

    monkeypatch.setattr(folder_users, "running", unreadable)

    _code, answer = _clean(capsys, "--apply")

    assert _by_name(answer)["done"] == ("keep", "the running processes could not be checked: no list here")
    assert done.is_dir() and world.removed() == []


def test_from_a_coordinators_terminal_every_run_is_asked(world, capsys):
    world.workspace("other-runs-worker")
    worktree_id = world.answers["worktrees"][-1]["worktreeId"]
    world.set(scope="bound", runs={"run_a": [], "run_b": [worker(worktree_id, "active")]})

    _code, answer = _clean(capsys)

    assert _by_name(answer)["other-runs-worker"][1] == "a worker still has its terminal open in it"


@pytest.mark.parametrize("trouble", [{"silent": "orchestration"}, {"silent": "terminal"}, {"truncated": True},
                                     {"lost_cursor": True}, {"worker_pages": [[{"terminalState": "released"}]]}])
def test_a_partial_answer_from_orca_removes_nothing(world, capsys, trouble):
    done = world.workspace("done")
    world.set(**trouble)

    code, answer = _clean(capsys, "--apply")

    assert code == 1 and answer["ok"] is False and answer["remedy"]
    assert done.is_dir() and world.removed() == []


def test_orca_going_silent_halfway_stops_there_and_still_reports_what_went(world, capsys):
    world.workspace("first")
    second = world.workspace("second")
    world.set(silent_after_rm="terminal")

    code, answer = _clean(capsys, "--apply")

    assert code == 1 and answer["changed"] is True
    assert _by_name(answer)["first"][0] == "removed"
    assert _by_name(answer)["second"][0] == "refused" and "did not answer" in _by_name(answer)["second"][1]
    assert second.is_dir() and world.removed() == ["first"]


def test_a_refusal_is_reported_and_the_next_one_is_still_removed(world, capsys):
    stuck = world.workspace("stuck")
    world.workspace("done")
    world.set(refuse=["stuck"])

    code, answer = _clean(capsys, "--apply")

    assert code == 1 and answer["ok"] is False
    assert _by_name(answer)["stuck"] == ("refused", "a terminal did not stop")
    assert _by_name(answer)["done"][0] == "removed"
    assert stuck.is_dir()


def test_a_workspace_orca_removed_in_the_meantime_is_not_a_failure(world, capsys):
    taken = world.workspace("taken")
    world.set(taken=["taken"])

    code, answer = _clean(capsys, "--apply")

    assert code == 0 and _by_name(answer)["taken"][0] == "removed"
    assert not taken.exists()


def test_without_an_integration_branch_nothing_is_removable(world, capsys):
    world.workspace("done")

    _code, answer = _clean(capsys, "--into", "origin/nowhere")

    assert _by_name(answer)["done"] == ("keep", "no integration branch to compare with (name it with --into)")


def test_the_text_for_a_phone_says_what_can_go_what_stays_and_the_next_command(world, capsys):
    world.workspace("done")
    (world.workspace("dirty") / "new-file").write_text("x", encoding="utf-8")

    assert main(["orca", "clean"]) == 0
    out = capsys.readouterr().out

    assert out.splitlines()[0] == "Can be removed: 1, Staying: 2"
    assert "- done: its head is already in origin/developer" in out
    assert "- dirty: 1 file(s) not committed" in out
    assert "nexgen orca clean --apply" in out


def _pushed(world, name: str, **row) -> Path:
    """A workspace with one commit that is on a branch of origin and nowhere else."""
    path = world.workspace(name, **row)
    _commit(path, f"only-on-{name}")
    _git(path, "push", "-q", "origin", name)
    return path


def _by_an_agent(hours_ago: float = 48) -> dict:
    """What `worktree ps` says of a workspace an agent created and nobody has used since."""
    return {"botOwner": {"botId": "b1", "how": "created"}, "lastActivityAt": int((time.time() - hours_ago * 3600) * 1000)}


def test_commits_already_on_a_branch_of_origin_let_the_workspace_go(world, capsys):
    pushed = world.workspace("pushed", **_by_an_agent())
    _commit(pushed, "only-on-my-branch")
    _git(pushed, "push", "-q", "origin", "pushed")
    half = world.workspace("half", **_by_an_agent())
    _commit(half, "sent")
    _git(half, "push", "-q", "origin", "half")
    _commit(half, "not-sent")

    _code, answer = _clean(capsys)

    found = _by_name(answer)
    assert found["pushed"] == ("removable", "its commits are already on origin/pushed")
    assert found["half"] == ("keep", "2 commit(s) are not in origin/developer")


def test_a_branch_deleted_on_origin_proves_nothing(world, capsys):
    stale = world.workspace("stale", **_by_an_agent())
    _commit(stale, "only-here-now")
    _git(stale, "push", "-q", "origin", "stale")
    _git(world.root / "origin.git", "update-ref", "-d", "refs/heads/stale")

    _code, answer = _clean(capsys)

    assert _by_name(answer)["stale"] == ("keep", "1 commit(s) are not in origin/developer")


@pytest.mark.parametrize("row, but", [
    ({"lastActivityAt": _by_an_agent()["lastActivityAt"]}, "you opened it"),
    ({**_by_an_agent(), "botOwner": {"botId": "b1", "how": "adopted"}}, "you opened it"),
    ({**_by_an_agent(), "botOwner": None, "parentWorktreeId": "repo::elsewhere"}, "you opened it"),
    (_by_an_agent(hours_ago=23), "it was used in the last 24 hours"),
    ({**_by_an_agent(), "lastActivityAt": None}, "Orca does not say when it was last used"),
])
def test_only_on_origin_stays_unless_an_agent_made_it_and_left_it_for_a_day(world, capsys, row, but):
    _pushed(world, "waiting", **row)

    _code, answer = _clean(capsys, "--apply")

    assert _by_name(answer)["waiting"] == ("keep", f"its commits are safe on origin/waiting, but {but}")
    assert world.removed() == []


def test_a_pinned_workspace_stays_even_when_it_is_merged(world, capsys):
    world.workspace("mine", isPinned=True, **_by_an_agent())

    _code, answer = _clean(capsys, "--apply")

    assert _by_name(answer)["mine"] == ("keep", "it is pinned") and world.removed() == []


def test_a_merged_one_goes_whoever_made_it_and_however_recent(world, capsys):
    world.workspace("merged")

    _code, answer = _clean(capsys)

    assert _by_name(answer)["merged"][0] == "removable"


def test_a_branch_that_moved_on_origin_counts_only_while_it_still_holds_the_head(world, capsys):
    ahead = _pushed(world, "ahead", **_by_an_agent())
    _commit(ahead, "pushed-later-by-somebody")
    _git(ahead, "push", "-q", "origin", "ahead")
    _git(ahead, "reset", "-q", "--hard", "HEAD~1")
    rewritten = _pushed(world, "rewritten", **_by_an_agent())
    _git(world.root / "origin.git", "update-ref", "refs/heads/rewritten", "refs/heads/main")

    _code, answer = _clean(capsys)

    assert _by_name(answer)["ahead"] == ("removable", "its commits are already on origin/ahead")
    assert _by_name(answer)["rewritten"][0] == "keep" and rewritten.is_dir()


def test_hundreds_of_branches_on_origin_cost_a_handful_of_processes(world, monkeypatch):
    mine = _pushed(world, "zzz-mine")
    base = _git(world.main, "rev-parse", "origin/developer")
    for repo, prefix in ((world.root / "origin.git", "refs/heads"), (world.main, "refs/remotes/origin")):
        subprocess.run(["git", "-C", str(repo), "update-ref", "--stdin"], check=True, **no_window_kwargs(),
                       # bytes: a Windows pipe in text mode would add a carriage return git refuses
                       input="".join(f"create {prefix}/other-{n:03} {base}\n" for n in range(300)).encode())
    launched: list[tuple] = []
    real = orca_clean.run_git
    monkeypatch.setattr(orca_clean, "run_git", lambda *a, **k: launched.append(a[1:]) or real(*a, **k))

    assert orca_clean.on_origin(mine) == "zzz-mine"
    assert len(launched) == 2, launched


def test_a_clone_that_fetches_only_some_branches_still_finds_its_own_on_origin(world, capsys):
    """Such a clone keeps no local copy of the branch it pushed, so nothing local can name the candidate."""
    _git(world.main, "config", "remote.origin.fetch", "+refs/heads/developer:refs/remotes/origin/developer")
    _pushed(world, "narrow", **_by_an_agent())
    assert not _git(world.main, "for-each-ref", "refs/remotes/origin/narrow")

    _code, answer = _clean(capsys)

    assert _by_name(answer)["narrow"] == ("removable", "its commits are already on origin/narrow")
