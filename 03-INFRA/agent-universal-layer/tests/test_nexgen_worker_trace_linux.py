"""The cleanup of a worker on a computer with systemd and several users, and in OpenCode."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from nexgen_core import process_table, save_reminders, worker_trace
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


@pytest.fixture
def linux(monkeypatch, machine):
    """A Linux with `systemd-run`, scripted: records what it was asked to start."""
    seen = {"run": [], "delivered": [], "code": 0}
    monkeypatch.setattr(worker_trace.sys, "platform", "linux")
    monkeypatch.setattr(worker_trace.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(worker_trace, "delivered", seen["delivered"].append)
    monkeypatch.delenv("NEXGEN_APART", raising=False)

    def run(argv, **kw):
        seen["run"].append(argv)
        seen["read_as"] = (kw.get("encoding"), kw.get("errors"))
        return subprocess.CompletedProcess(argv, seen["code"], "", "Failed to parse argument")

    monkeypatch.setattr(worker_trace.subprocess, "run", run)
    return seen


def test_on_linux_the_waiting_cleaner_is_a_service_with_a_closed_list_of_variables(linux, monkeypatch):
    monkeypatch.setenv("ORCA_CLI_COMMAND", "/opt/orca/orca-ide")
    monkeypatch.setenv("ORCA_AGENT_LAUNCH_TOKEN", "not-for-a-command-line")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-for-a-command-line")
    argv = ["worker_trace.py", "delivered", "structworker_a"]
    assert worker_trace.main(argv) == 0
    (service,) = linux["run"]
    assert service[1:4] == ["--user", "--collect", "--quiet"] and "--scope" not in service
    assert service[-4:] == [sys.executable, *argv]
    assert "--setenv=ORCA_CLI_COMMAND=/opt/orca/orca-ide" in service and "--setenv=NEXGEN_APART=1" in service
    assert f"--setenv=PATH={os.environ['PATH']}" in service
    assert not any("not-for-a-command-line" in word for word in service)
    given = {word.split("=")[1] for word in service if word.startswith("--setenv=")}
    assert given <= {*worker_trace.SERVICE_ENV, "NEXGEN_APART"}
    assert linux["delivered"] == []  # the service does the waiting, this program ends
    assert linux["read_as"] == ("utf-8", "replace")
    monkeypatch.setenv("NEXGEN_APART", "1")  # the program the service starts
    assert worker_trace.main(argv) == 0
    assert linux["delivered"] == ["structworker_a"] and len(linux["run"]) == 1
    assert "NEXGEN_APART" not in os.environ


def test_a_refused_service_is_logged_and_the_cleaner_waits_where_it_is(linux):
    linux["code"] = 1
    assert worker_trace.main(["worker_trace.py", "delivered", "structworker_a"]) == 0
    assert linux["delivered"] == ["structworker_a"] and len(linux["run"]) == 1
    assert "Failed to parse argument" in (worker_trace.resolve_state_dir() / "worker-trace.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("hook", ["nexgen-save-reminder.mjs", "claude-vault-checkpoint.mjs"])
def test_the_owner_is_the_agent_not_the_hook_that_names_a_home_like_a_cli(machine, monkeypatch, hook):
    """A user called `openclaw`: every path under that home reads like the package of that CLI."""
    home = "/srv/openclaw"
    table = [
        process_table.Entry(10, 1, "claude", ("claude",), 1.0, True),
        process_table.Entry(11, 10, "sh", ("sh", "-c", f'node "{home}/.claude/{hook}" claude stop'), 2.0, True),
        process_table.Entry(12, 11, "node", ("node", f"{home}/.claude/{hook}", "claude", "stop"), 3.0, True),
        process_table.Entry(13, 12, "python3", ("python3", f"{home}/.nexgen-engine/03-INFRA/scripts/nexgen_core/worker_trace.py",
                                                "birth", "structworker_a"), 4.0, True),
    ]
    monkeypatch.setattr(worker_trace.process_table, "running", lambda: table)
    monkeypatch.setattr(worker_trace.os, "getpid", lambda: 13)
    assert worker_trace._owner().pid == 10


@pytest.mark.parametrize("terminal", ["active", "reclaimable", "retained", "release_pending", "release_unknown"])
def test_the_sweep_leaves_a_delivered_worker_whose_terminal_is_open(machine, monkeypatch, terminal):
    folder = _card(worker_trace.root() / "structworker_open", owner=2**22 - 3, owner_started=1.0)
    finished = []
    monkeypatch.setattr(worker_trace, "finish", lambda handle, run: finished.append(handle))
    monkeypatch.setattr(worker_trace, "states", lambda: {"structworker_open": ("succeeded", terminal, "run")})
    worker_trace.sweep_dead("structworker_new")
    assert finished == [] and folder.exists()
    monkeypatch.setattr(worker_trace, "states", lambda: {"structworker_open": ("failed", "released", "run")})
    worker_trace.sweep_dead("structworker_new")
    assert finished == ["structworker_open"]


@pytest.mark.parametrize("command, starts", [
    ("orca orchestration send --from x --type worker_done --subject done", 1),
    ("orca orchestration send --from x --type escalation --subject 'worker_done later'", 0),
    ("ls", 0),
])
def test_opencode_starts_the_cleanup_from_the_command_that_delivers(tmp_path, command, starts):
    """The coordinator may close the terminal before the turn ends: the command itself is the signal, once."""
    program = tmp_path / "program.py"
    program.write_text("import sys,os\nopen(os.environ['NEXGEN_TEST_LOG'],'a').write(sys.argv[1]+'\\n')\n", encoding="utf-8")
    plugin = tmp_path / "plugin"
    shutil.copytree(HOOKS, plugin)
    config = {"enabled": False, "cleanup": True, "worker": [sys.executable, str(program)], "workerFolder": "nexgen-7"}
    (plugin / "nexgen-save-reminder.config.json").write_text(json.dumps(config), encoding="utf-8")
    card = tmp_path / "temp" / "nexgen-7" / "structworker_oc"
    card.mkdir(parents=True)
    (card / ".nexgen-card.json").write_text("{}", encoding="utf-8")
    log = tmp_path / "log"
    log.write_text("", encoding="utf-8")
    event = json.dumps({"sessionID": "s", "tool": "bash", "input": {"command": command}})
    script = (f"const p=(await import({json.dumps((plugin / 'opencode-save-reminder-plugin.mjs').as_uri())})).default;"
              "const hooks={};const add=(n,h)=>{hooks[n]=h};let push;const ended=new Promise((r)=>{push=r});"
              "await p.setup({session:{hook:add},tool:{hook:add},shell:{hook:add},event:{async *subscribe(){"
              "await ended;yield {type:'session.idle',data:{sessionID:'s'}}}}});"
              f"await hooks['execute.after']({event});await hooks['execute.after']({event});"
              "const wait=()=>new Promise((r)=>setTimeout(r,1500));await wait();"
              "const {readFileSync}=await import('node:fs');console.log(readFileSync(process.env.NEXGEN_TEST_LOG,'utf8').split(/\\r?\\n/).length-1);"
              "push();await wait()")
    temp = str(tmp_path / "temp")
    env = {**os.environ, worker_trace.HANDLE: "structworker_oc", "NEXGEN_TEST_LOG": str(log),
           "TMP": temp, "TEMP": temp, "TMPDIR": temp}
    before_the_turn_ends = subprocess.run([shutil.which("node"), "--input-type=module", "-e", script], env=env, check=True,
                                          capture_output=True, text=True, timeout=30, **no_window_kwargs()).stdout
    assert int(before_the_turn_ends) == starts
    # without a delivering command the end of the turn is what starts it: once in every case
    assert log.read_text(encoding="utf-8").split() == ["delivered"]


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
