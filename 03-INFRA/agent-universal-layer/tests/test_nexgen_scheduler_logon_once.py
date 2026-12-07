"""At sign-in the engine starts once, and no backup piles up or lands where Windows opens files."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import files, scheduler, scheduler_startup  # noqa: E402


def _machine(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    (home / ".local" / "bin" / "nexgen.cmd").write_text("synthetic", encoding="utf-8")
    appdata = tmp_path / "appdata"
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setattr(scheduler, "_host_mutations_disabled", lambda: False)
    monkeypatch.setattr(scheduler, "_remove_legacy_update_check", lambda *a: None)
    monkeypatch.setattr(scheduler, "_scheduled_task_invokes_wrapper", lambda *a: True)

    def run():
        scheduler.install_scheduled_task(home=home, engine_root=tmp_path, vault_data=tmp_path,
                                         vault=tmp_path, branch="main", log=lambda _m: None)

    return home, scheduler_startup.startup_script(appdata), run


def test_an_unchanged_wrapper_is_not_rewritten_and_old_copies_are_pruned(tmp_path, monkeypatch):
    home, _, run = _machine(tmp_path, monkeypatch)
    run()
    state = home / ".local" / "state"
    wrapper = state / "start-agent-sync-hidden.vbs"
    first = wrapper.read_bytes()
    assert b"\r\r\n" not in first
    (state / "start-agent-sync-hidden.vbs.bak-20261207-042700-1-abc.bak").write_bytes(first)
    (state / "start-agent-sync-hidden.vbs.mine").write_bytes(b"by hand")
    run()
    assert wrapper.read_bytes() == first
    assert sorted(p.name for p in state.glob("start-agent-sync-hidden.vbs*")) == [
        "start-agent-sync-hidden.vbs", "start-agent-sync-hidden.vbs.mine"]


def test_crlf_text_is_written_once(tmp_path):
    target = tmp_path / "x.vbs"
    assert files.write_text_if_changed(target, "a\r\nb\r\n") is True
    assert target.read_bytes() == b"a\r\nb\r\n"
    assert files.write_text_if_changed(target, "a\r\nb\r\n") is False


def test_the_3_4_0_startup_copy_goes_when_the_logon_task_exists(tmp_path, monkeypatch):
    _, startup, run = _machine(tmp_path, monkeypatch)
    startup.parent.mkdir(parents=True)
    startup.write_text('processEnv("AGENT_ENGINE_ROOT") = "x"\nshell.Run c & " guard", 0, True\n', encoding="utf-8")
    stray = startup.with_name(startup.name + ".pre-startup-20260101-000000-a.bak")
    stray.write_text("old", encoding="utf-8")
    other = startup.with_name("Start My Tunnel.vbs")
    other.write_text("mine", encoding="utf-8")
    run()
    assert not startup.exists() and not stray.exists()
    assert other.read_text(encoding="utf-8") == "mine"


def test_a_retired_task_that_cannot_be_deleted_gets_a_script_that_does_nothing(tmp_path, monkeypatch):
    def denied(args, **_kwargs):
        return subprocess.CompletedProcess(args, int("/Delete" in args), "", "")

    monkeypatch.setattr(scheduler, "_run_external", denied)  # no real Task Scheduler
    scheduler._remove_legacy_update_check(tmp_path, lambda _m: None)
    wrapper = tmp_path / ".local" / "state" / scheduler.LEGACY_UPDATE_CHECK_WRAPPER
    assert wrapper.read_text(encoding="utf-8").startswith("'")


def test_the_copy_of_a_startup_script_goes_through_the_single_writer(tmp_path, monkeypatch):
    written: list[bytes] = []
    real = files.atomic_write_bytes
    monkeypatch.setattr(files, "atomic_write_bytes", lambda path, data: (written.append(data), real(path, data)))
    startup = scheduler_startup.startup_script(tmp_path)
    startup.parent.mkdir(parents=True)
    startup.write_bytes(b"previous")
    scheduler_startup._install_startup_fallback(tmp_path, "new", True, lambda _m: None)
    assert written == [b"previous"]
