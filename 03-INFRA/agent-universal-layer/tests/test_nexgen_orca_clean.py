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
from pathlib import Path

import pytest

from nexgen_core import folder_users, i18n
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
if args[:2] == ["orchestration", "run-list"]:
    ok({"runs": [{"id": run} for run in scenario.get("runs", {})]})
if args[:2] == ["orchestration", "worker-list"]:
    if value("--run"):
        ok({"workers": scenario["runs"][value("--run")], "scope": {"source": "flag"}})
    pages = scenario.get("worker_pages", [[]])
    at = int(value("--cursor") or 0)
    result = {"workers": pages[at], "scope": {"source": scenario.get("scope", "all")}}
    if at + 1 < len(pages):
        result["nextCursor"] = str(at + 1)
    ok(result)
if args[:2] == ["worktree", "rm"]:
    wanted = value("--worktree")[len("id:"):]
    path = wanted.split("::", 1)[1]
    if os.path.basename(path) in scenario.get("refuse", []):
        print(json.dumps({"ok": False, "error": {"message": "a terminal did not stop"}}))
        sys.exit(1)
    done = subprocess.run(["git", "-C", scenario["main"], "worktree", "remove", path], capture_output=True,
                          creationflags=0x08000000 if os.name == "nt" else 0)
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
        worker_pages=[[{"workspace": ids["finished"], "terminalState": "released"}],
                      [{"workspace": ids["working"], "terminalState": "reclaimable"}]],
        terminals=[{"worktreeId": ids["terminal"], "agentIdentity": "codex"}, {"worktreeId": ids["shell"]}])

    _code, answer = _clean(capsys)

    found = _by_name(answer)
    assert found["working"] == ("keep", "a worker still has its terminal open in it")
    assert found["chat"] == ("keep", "an agent is open in it")
    assert found["terminal"] == ("keep", "an agent is open in it")
    assert found["shell"][0] == "removable" and found["finished"][0] == "removable"
    assert [w["shells"] for w in answer["workspaces"] if w["name"] == "shell"] == [1]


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
    world.set(scope="bound", runs={"run_a": [], "run_b": [{"workspace": worktree_id, "terminalState": "active"}]})

    _code, answer = _clean(capsys)

    assert _by_name(answer)["other-runs-worker"][1] == "a worker still has its terminal open in it"


@pytest.mark.parametrize("trouble", [{"silent": "orchestration"}, {"silent": "terminal"}, {"truncated": True}])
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
