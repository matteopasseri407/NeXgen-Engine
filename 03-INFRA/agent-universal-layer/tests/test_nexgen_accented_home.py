"""A person called "Nicolò D'Amico" gets a working NeXgen on Windows.

Windows reads a `.cmd`, a `.vbs` and a task's export in its own code pages, not in UTF-8. A path through the
person's folder written into one of those became another path, and `nexgen` answered "can't open file". The
live part installs into a throwaway home with an accent, a space and an apostrophe in its path, then starts what
the engine wrote the way Windows starts it.
"""
from __future__ import annotations

import json
import os
import shutil
import string
import subprocess
import sys
from pathlib import Path

import pytest
import test_nexgen_uninstall as sandbox
import test_nexgen_update_interrupted as interrupted

from nexgen_core import scheduler, shims, updater_rescue
from nexgen_core.module_install import shim_path
from nexgen_core.processes import no_window_kwargs
from nexgen_local import gate_startup

NAME = "Nicolò D'Amico"
WHY = "cmd.exe, Windows Script Host and Task Scheduler exist only there"


def _start(command, env: dict, **more) -> subprocess.CompletedProcess:
    return subprocess.run(command, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600, check=False, **{"stdin": subprocess.DEVNULL, **more}, **no_window_kwargs())


@pytest.mark.skipif(sys.platform != "win32", reason=WHY)
def test_install_status_hook_task_wrapper_and_uninstall_work_under_an_accented_name(tmp_path):
    home, env, before = sandbox._install(tmp_path / NAME, "MULTI", sandbox.OWN)
    launcher = home / ".local" / "bin" / "nexgen.cmd"
    assert NAME not in launcher.read_text(encoding="utf-8")

    status = _start(["cmd.exe", "/d", "/c", str(launcher), "info"], env)
    assert status.returncode == 0, status.stdout[-2000:] + status.stderr[-2000:]

    if shutil.which("node", path=env["PATH"]):
        hooks = json.loads((home / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
        commands = [h["command"] for groups in hooks.values() for g in groups for h in g["hooks"] if "nexgen" in h["command"]]
        assert commands, hooks
        ran = _start(commands[0], env, shell=True, input="{}", stdin=None)
        assert "Cannot find module" not in ran.stderr, ran.stderr[-2000:]

    wrapper = home / ".local" / "state" / "start-agent-sync-hidden.vbs"  # written, never registered
    probe = wrapper.with_name("probe.vbs")
    probe.write_bytes(wrapper.read_bytes().replace(b'" guard"', b'" --version"'))
    started = _start(["cscript.exe", "//nologo", str(probe)], env)
    assert started.returncode == 0, started.stdout + started.stderr
    probe.unlink()

    sandbox._run_installed(home, env, "uninstall", "--yes")
    assert sandbox._difference(before, sandbox._snapshot(home)) == {}


@pytest.fixture
def other_disk(tmp_path):
    """A second drive letter over a temporary folder, removed afterwards: no real second disk is needed."""
    letter = next(c for c in reversed(string.ascii_uppercase) if not os.path.exists(f"{c}:\\"))
    (tmp_path / "disk").mkdir()
    subprocess.run(["subst", f"{letter}:", str(tmp_path / "disk")], check=True, **no_window_kwargs())
    try:
        yield Path(f"{letter}:\\")
    finally:
        subprocess.run(["subst", f"{letter}:", "/D"], check=False, **no_window_kwargs())


@pytest.mark.xdist_group("serial")
@pytest.mark.skipif(sys.platform != "win32", reason=WHY)
def test_after_a_killed_update_the_command_repairs_from_a_state_folder_on_another_disk(tmp_path, monkeypatch, other_disk):
    home = tmp_path / NAME
    home.mkdir()
    plain = interrupted._stalling

    def release(repo: Path, version: str) -> None:  # an entry that differs between versions: git rewrites it
        with monkeypatch.context() as patch:
            patch.setattr(interrupted, "STALLING_ENTRY", f"{interrupted.STALLING_ENTRY}# {version}\n")
            plain(repo, version)

    monkeypatch.setattr(interrupted, "_stalling", release)
    _origin, engine = interrupted._fixture(home)
    state, marker = other_disk / NAME / "state", tmp_path / "marker"
    marker.mkdir()
    usual = interrupted._env
    monkeypatch.setattr(interrupted, "_env", lambda *a: {**usual(*a), "AGENT_STATE_DIR": str(state)})
    monkeypatch.setenv("AGENT_STATE_DIR", str(state))
    launchers = shims.install_shims(scripts_dir=engine / "03-INFRA" / "scripts", bin_dir=home / ".local" / "bin", home=home)
    launcher = next(Path(item) for item in launchers if Path(item).stem == "nexgen")
    assert launcher.read_bytes().decode("utf-8").count(NAME) == 0

    interrupted._run_until_it_hangs_at("merge", engine, marker, None)
    assert updater_rescue.script(state).exists(), "the kill left no spare copy to start from"
    (engine / interrupted.ENTRY).write_bytes(b"")  # the power went before the disk had the file

    env = {**interrupted._env(engine, None), "HOME": str(home), "USERPROFILE": str(home), "FIXTURE_MARKER_DIR": str(marker),
           "NEXGEN_DISABLE_HOST_MUTATIONS": "1"}
    del env["AGENT_ENGINE_ROOT"]
    ran = _start(["cmd.exe", "/d", "/c", str(launcher), "doctor", "--summary"], env)

    assert ran.returncode == 0 and "FAIL=0" in ran.stdout, ran.stdout + ran.stderr
    assert not updater_rescue.script(state).exists()


@pytest.mark.skipif(sys.platform != "win32", reason=WHY)
def test_the_logon_entry_of_the_local_gate_starts_from_an_accented_folder(tmp_path):
    command = tmp_path / NAME / "nexgen.cmd"
    command.parent.mkdir()
    command.write_text('@echo ran>"%~dp0ran.txt"\n', encoding="utf-8")
    script = tmp_path / "gate.vbs"
    script.write_text(gate_startup.startup_script(str(command)).replace("0, False", "0, True"), encoding="utf-8", newline="")

    _start(["cscript.exe", "//nologo", str(script)], None)

    assert command.with_name("ran.txt").is_file()
    assert script.read_bytes().isascii()


def test_a_module_launcher_does_not_spell_the_persons_folder(tmp_path, monkeypatch):
    from nexgen_core import module_install

    home = tmp_path / NAME
    target = home / "tools" / "run.cmd"
    target.parent.mkdir(parents=True)
    target.write_text("@exit /b 0\n", encoding="utf-8")
    monkeypatch.setattr(module_install, "IS_WINDOWS", True)
    module = type("M", (), {"id": "m", "provides": type("P", (), {"shims": [("demo", str(target))]})})()

    module_install.install_shims(module, home)

    text = shim_path(home / ".local" / "bin", "demo").read_text(encoding="utf-8")
    assert NAME not in text and "%~dp0" in text


@pytest.mark.skipif(sys.platform != "win32", reason=WHY)
def test_the_answer_of_task_scheduler_is_read_in_its_own_code_page(monkeypatch):
    answer = f"<Arguments>{NAME}</Arguments>".encode("oem")
    monkeypatch.setattr(subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(
        args, 0, answer if "encoding" not in kw else answer.decode("utf-8", "replace"), b""))

    assert NAME in scheduler._run_external(["schtasks.exe", "/Query"]).stdout


def test_the_printed_command_appends_the_rules_in_utf8_on_windows(monkeypatch):
    from nexgen_core import first_run

    monkeypatch.setattr(first_run.sys, "platform", "win32")

    command = first_run.rules_command(Path("home"), Path(NAME) / "AGENTS.md")

    assert "-Encoding utf8" in command
