"""The cleanup of a worker on a computer with systemd and several users, and in OpenCode."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from nexgen_core import save_reminders, worker_trace
from nexgen_core.processes import no_window_kwargs

HOOKS = Path(worker_trace.__file__).parents[2] / "agent-universal-layer" / "hooks"


@pytest.fixture
def machine(monkeypatch, tmp_path):
    monkeypatch.setattr(worker_trace, "root", lambda: tmp_path / "nexgen-1000")
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(worker_trace, "programs_of", lambda handle, born: ([], 0))
    return tmp_path


def _card(folder: Path, **card) -> Path:
    folder.mkdir(parents=True)
    (folder / worker_trace.CARD).write_text(json.dumps(card), encoding="utf-8")
    return folder


class _Moved(Exception):
    pass


@pytest.fixture
def linux(monkeypatch, machine):
    """A Linux with `systemd-run`, scripted: records the probe and the replacement of the program."""
    seen = {"probe": [], "exec": [], "delivered": []}
    monkeypatch.setattr(worker_trace.sys, "platform", "linux")
    monkeypatch.setattr(worker_trace.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(worker_trace, "delivered", seen["delivered"].append)
    monkeypatch.delenv("NEXGEN_APART", raising=False)

    def replaced(path, argv):
        seen["exec"].append(argv)
        raise _Moved

    monkeypatch.setattr(worker_trace.os, "execv", replaced)
    return seen


def _bus(monkeypatch, seen, code):
    monkeypatch.setattr(worker_trace.subprocess, "run",
                        lambda argv, **_kw: seen["probe"].append(argv) or subprocess.CompletedProcess(argv, code))


def test_on_linux_the_waiting_cleaner_leaves_the_terminals_scope(linux, monkeypatch):
    _bus(monkeypatch, linux, 0)
    argv = ["worker_trace.py", "delivered", "structworker_a"]
    with pytest.raises(_Moved):
        worker_trace.main(argv)
    assert linux["exec"][0][1:5] == ["--user", "--scope", "--collect", "--quiet"]
    assert linux["exec"][0][-4:] == [sys.executable, *argv]
    # the moved program does not move again, and leaves no mark for what it starts
    assert worker_trace.main(argv) == 0
    assert linux["delivered"] == ["structworker_a"] and len(linux["exec"]) == 1
    assert "NEXGEN_APART" not in os.environ


def test_without_a_user_manager_it_waits_where_it_is(linux, monkeypatch):
    _bus(monkeypatch, linux, 1)
    assert worker_trace.main(["worker_trace.py", "delivered", "structworker_a"]) == 0
    assert linux["delivered"] == ["structworker_a"] and linux["exec"] == []


def test_the_hooks_folder_name_is_the_programs(tmp_path):
    sidecar = json.loads(save_reminders.config_text(save_reminders.ReminderSettings(), tmp_path))
    assert sidecar["workerFolder"] == worker_trace.root().name
    assert worker_trace.root().name == (f"nexgen-{os.getuid()}" if hasattr(os, "getuid") else "nexgen")


def test_a_folder_under_the_old_shared_name_is_cleared(machine, monkeypatch):
    old = _card(machine / "nexgen" / "structworker_old", owner=2**22 - 3, owner_started=1.0)
    monkeypatch.setattr(worker_trace, "states", lambda: {"structworker_old": ("failed", "released", "")})
    worker_trace.sweep_dead("structworker_new")
    assert not old.exists()
    worker_trace.sweep_dead("structworker_new")
    assert not (machine / "nexgen").exists()


def test_another_users_folders_are_not_looked_at(machine, monkeypatch):
    theirs = _card(machine / "nexgen" / "structworker_theirs", owner=2**22 - 3, owner_started=1.0)
    monkeypatch.setattr(worker_trace.os, "getuid", lambda: theirs.lstat().st_uid + 1, raising=False)
    monkeypatch.setattr(worker_trace, "states", lambda: {"structworker_theirs": ("failed", "released", "")})
    worker_trace.sweep_dead("structworker_new")
    assert theirs.exists() and worker_trace.stale() == []


def test_a_folder_that_vanishes_during_the_sweep_does_not_stop_it(machine, monkeypatch):
    gone = _card(worker_trace.root() / "structworker_gone", owner=2**22 - 3, owner_started=1.0)
    other = _card(worker_trace.root() / "structworker_other", owner=2**22 - 3, owner_started=1.0)
    os.utime(other, (1, 1))

    def meanwhile():
        shutil.rmtree(gone)
        return {}

    monkeypatch.setattr(worker_trace, "states", meanwhile)
    worker_trace.sweep_dead("structworker_new")
    assert not other.exists()


@pytest.mark.parametrize("sidecar", [{"cleanup": True}, {"cleanup": False}])
def test_an_opencode_workers_commands_write_in_its_folder(tmp_path, sidecar):
    """The plugin's shell hook: the card is made before the first command, which gets the folder as TMPDIR."""
    birth = tmp_path / "birth.py"
    birth.write_text("import os,sys,pathlib\n"
                     "f=pathlib.Path(os.environ['NEXGEN_TEST_TEMP'])/'nexgen-7'/sys.argv[2]\n"
                     "f.mkdir(parents=True,exist_ok=True)\n(f/'.nexgen-card.json').write_text('{}')\n", encoding="utf-8")
    plugin = tmp_path / "plugin"
    shutil.copytree(HOOKS, plugin)
    config = {"enabled": False, "worker": [sys.executable, str(birth)], "workerFolder": "nexgen-7", **sidecar}
    (plugin / "nexgen-save-reminder.config.json").write_text(json.dumps(config), encoding="utf-8")
    temp = tmp_path / "temp"
    temp.mkdir()
    script = (f"const p=(await import({json.dumps((plugin / 'opencode-save-reminder-plugin.mjs').as_uri())})).default;"
              "const hooks={};const add=(n,h)=>{hooks[n]=h};"
              "await p.setup({session:{hook:add},tool:{hook:add},shell:{hook:add}});"
              "const e={env:{}};await hooks['create.before'](e);console.log(JSON.stringify(e.env))")
    env = {**os.environ, worker_trace.HANDLE: "structworker_oc", "NEXGEN_TEST_TEMP": str(temp),
           "TMP": str(temp), "TEMP": str(temp), "TMPDIR": str(temp)}
    out = subprocess.run([shutil.which("node"), "--input-type=module", "-e", script], env=env, check=True,
                         capture_output=True, text=True, timeout=30, **no_window_kwargs()).stdout
    folder = str(temp / "nexgen-7" / "structworker_oc")
    wanted = {"TMP": folder, "TEMP": folder, "TMPDIR": folder} if sidecar["cleanup"] else {}
    assert json.loads(out) == wanted


@pytest.mark.parametrize("manifest, reminders, cleanup", [
    ("", True, True), ("save_reminders: false\n", False, True), ("worker_cleanup: false\n", True, False),
])
def test_reminders_and_cleanup_are_two_switches(tmp_path, manifest, reminders, cleanup):
    path = tmp_path / "03-INFRA" / "agent-universal-layer" / "permissions" / "manifest.yaml"
    path.parent.mkdir(parents=True)
    path.write_text("version: 1\n" + manifest, encoding="utf-8")
    settings = save_reminders.read_settings(tmp_path)
    assert (settings.enabled, settings.cleanup, settings.deployed) == (reminders, cleanup, True)


def test_with_reminders_off_the_hooks_stay_for_the_cleanup_and_ask_nothing(tmp_path, monkeypatch):
    from nexgen_core.runtimes import REGISTRY

    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    REGISTRY["claude"].install_save_reminders(home, HOOKS, save_reminders.ReminderSettings(enabled=False))
    assert REGISTRY["claude"].save_reminder_events(home) == ("SessionStart", "PreCompact", "Stop")
    env = {k: v for k, v in os.environ.items() if k != worker_trace.HANDLE}
    for argv, event in ((["nexgen-save-reminder.mjs", "claude", "precompact"], {}),
                        (["claude-vault-checkpoint.mjs"], {"hook_event_name": "SessionStart", "source": "compact"})):
        done = subprocess.run([shutil.which("node"), str(home / ".claude" / argv[0]), *argv[1:]], env=env, check=True,
                              input=json.dumps(event), capture_output=True, text=True, timeout=30, **no_window_kwargs())
        assert done.stdout == ""
