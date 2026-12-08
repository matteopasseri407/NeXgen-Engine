"""A task in a form that shows a console is rewritten by the next alignment (3.4.0 upgrade included)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import processes, scheduler, shims  # noqa: E402


def _install(tmp_path, monkeypatch, command: str) -> list[list[str]]:
    """One alignment over a machine whose tasks run `command` on the wrappers; returns the /Create calls."""
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    (home / ".local" / "bin" / "nexgen.cmd").write_text("synthetic", encoding="utf-8")
    state = home / ".local" / "state"
    created: list[list[str]] = []

    def fake(args, **_kwargs):
        if "/Create" in args:
            created.append(list(args))
        wrapper = "start-agent-heartbeat-hidden.vbs" if "Heartbeat" in " ".join(args) else "start-agent-sync-hidden.vbs"
        xml = f"<Exec><Command>{command}</Command><Arguments>\"{state / wrapper}\"</Arguments></Exec>"
        return subprocess.CompletedProcess(args, 0, xml, "")

    monkeypatch.setattr(scheduler, "_run_external", fake)  # no real Task Scheduler
    monkeypatch.setattr(scheduler, "_host_mutations_disabled", lambda: False)
    monkeypatch.setattr(scheduler, "_remove_legacy_update_check", lambda *a: None)
    scheduler.install_scheduled_task(
        home=home, engine_root=tmp_path, vault_data=tmp_path, vault=tmp_path, branch="main", log=lambda _m: None)
    return created


def test_a_task_that_starts_a_console_program_is_rewritten(tmp_path, monkeypatch):
    created = _install(tmp_path, monkeypatch, "cmd.exe")
    assert len(created) == 3
    assert all(call[call.index("/TR") + 1].startswith('wscript.exe "') for call in created)


def test_the_3_4_0_hidden_task_is_left_alone(tmp_path, monkeypatch):
    assert _install(tmp_path, monkeypatch, "wscript.exe") == []


def test_the_wrapper_runs_its_command_with_no_window(tmp_path):
    wrapper = scheduler._render_wrapper(
        script_path=tmp_path / "nexgen.cmd", engine_root=tmp_path, vault_data=tmp_path, vault=tmp_path,
        branch="main", mode="guard")
    assert '& " guard", 0, True' in wrapper


def test_an_old_launcher_is_rewritten(tmp_path, monkeypatch):
    monkeypatch.setattr(shims.sys, "platform", "win32")
    old = tmp_path / "bin" / "nexgen.cmd"
    old.parent.mkdir()
    old.write_text("@echo off\nrem NeXgen Engine auto-generated, do not edit by hand.\n", encoding="utf-8")
    changed: list[str] = []
    shims.install_shims(bin_dir=old.parent, home=tmp_path, changed=changed)
    assert str(old) in changed
    assert ":nexgen_done" in old.read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform != "win32", reason="runs wscript.exe")
@pytest.mark.parametrize("code", [0, 7])
def test_the_wrapper_reports_how_its_command_ended(tmp_path, code):
    """The task's record said 0 whatever happened: the wrapper dropped the exit code. `//B` keeps wscript silent."""
    launcher = tmp_path / "bin with space" / "nexgen.cmd"
    launcher.parent.mkdir()
    launcher.write_text(f"@exit /b {code}\r\n", encoding="utf-8")
    wrapper = tmp_path / "wrapper.vbs"
    wrapper.write_text(scheduler._render_wrapper(
        script_path=launcher, engine_root=tmp_path, vault_data=tmp_path, vault=tmp_path,
        branch="main", mode="guard"), encoding="utf-8", newline="")

    done = subprocess.run(["wscript.exe", "//B", "//Nologo", str(wrapper)], timeout=60, check=False,
                          **processes.no_window_kwargs())

    assert done.returncode == code
