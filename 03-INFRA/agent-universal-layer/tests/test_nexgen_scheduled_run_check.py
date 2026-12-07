"""The doctor says when the scheduled sync itself failed or stopped, and when a hand-made override remains.

On 4.0.0 the Linux unit exited 2 on every run while the doctor printed FAIL=0: it looked at the timers and at the
unit's folder, never at how the last run ended.
"""
from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from nexgen_core import doctor_registry
from nexgen_core.beat import LIVENESS_FILE_NAME
from nexgen_core.checks import scheduled_run
from nexgen_core.report import Severity


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A fake machine of either platform with its schedule installed; nothing real is asked."""
    home, state = tmp_path / "home", tmp_path / "state"
    state.mkdir()
    answer = {"show": "Result=success\nExecMainStatus=0"}
    monkeypatch.setattr(scheduled_run, "host_mutations_disabled", lambda: False)
    monkeypatch.setattr(scheduled_run.shutil, "which", lambda _name: "/usr/bin/systemctl")
    monkeypatch.setattr(scheduled_run, "_systemctl", lambda _args: (0, answer["show"]))
    monkeypatch.setattr(scheduled_run, "_just_booted", lambda _grace: False)

    def build(platform: str, *, hours_ago: float | None = 0.1, show: str | None = None):
        monkeypatch.setattr(scheduled_run, "sys", SimpleNamespace(platform=platform))
        relative = (".local/state/start-agent-sync-hidden.vbs" if platform == "win32"
                    else ".config/systemd/user/agent-sync.service")
        (home / relative).parent.mkdir(parents=True, exist_ok=True)
        (home / relative).write_text("synthetic", encoding="utf-8")
        if hours_ago is not None:
            (state / LIVENESS_FILE_NAME).write_text(f"{time.time() - hours_ago * 3600}\n4.0.2\n", encoding="utf-8")
        if show is not None:
            answer["show"] = show
        return scheduled_run.check_scheduled_run(home, state)

    return build


def test_a_unit_whose_last_run_failed_is_a_failure_even_with_a_recent_cycle(machine):
    outcome = machine("linux", show="Result=exit-code\nExecMainStatus=2")

    assert outcome.severity == Severity.BROKEN
    assert "exit-code" in outcome.message and "2" in outcome.message
    assert "nexgen sync" in outcome.action and "journalctl" in outcome.action


def test_the_remedy_names_the_unit_that_was_judged(machine, monkeypatch):
    """Written into the sentence, `agent-sync.service` read as the retired `agent-sync` command."""
    monkeypatch.setattr(scheduled_run, "_SYNC_UNIT", "other.service")
    monkeypatch.setattr(scheduled_run, "_schedule_file", lambda home: Path(__file__))

    outcome = machine("linux", show="Result=exit-code\nExecMainStatus=2")

    assert "journalctl --user -u other.service" in outcome.action


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_a_schedule_that_has_not_completed_for_hours_is_a_failure(machine, platform):
    outcome = machine(platform, hours_ago=6)

    assert outcome.severity == Severity.BROKEN
    assert "6" in outcome.message and "nexgen sync" in outcome.action


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_a_recent_completed_run_is_ok(machine, platform):
    assert machine(platform).severity == Severity.OK


def test_an_old_cycle_right_after_boot_is_not_a_failure(machine, monkeypatch):
    monkeypatch.setattr(scheduled_run, "_just_booted", lambda _grace: True)

    assert machine("win32", hours_ago=20).severity == Severity.OK


def test_a_schedule_that_never_completed_a_run_is_undetermined(machine):
    assert machine("win32", hours_ago=None).severity == Severity.UNDETERMINED


def test_no_user_bus_still_judges_the_age(machine, monkeypatch):
    monkeypatch.setattr(scheduled_run, "_systemctl", lambda _args: (1, "Failed to connect to bus: No medium found"))

    assert machine("linux", hours_ago=6).severity == Severity.BROKEN
    assert machine("linux").severity == Severity.UNDETERMINED


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_a_machine_with_no_schedule_is_skipped(tmp_path, monkeypatch, platform):
    monkeypatch.setattr(scheduled_run, "sys", SimpleNamespace(platform=platform))

    assert scheduled_run.check_scheduled_run(tmp_path, tmp_path).severity == Severity.SKIPPED


def _drop_in(home: Path, text: str) -> Path:
    path = home / ".config" / "systemd" / "user" / "agent-sync.service.d" / "10-sync-verb.conf"
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_a_drop_in_that_replaces_the_command_is_a_warning_and_stays(tmp_path):
    path = _drop_in(tmp_path, "[Service]\nExecStart=\nExecStart=%h/.local/bin/nexgen sync apply\n")

    outcome = scheduled_run.check_unit_override(tmp_path)

    assert outcome.severity == Severity.WARN
    assert str(path) in outcome.message and "no longer needed, remove it" in outcome.message
    assert "daemon-reload" in outcome.action
    assert path.is_file()


def test_a_drop_in_that_leaves_the_command_alone_is_ok(tmp_path):
    _drop_in(tmp_path, "[Service]\nEnvironment=FOO=1\n")

    assert scheduled_run.check_unit_override(tmp_path).severity == Severity.OK


def test_the_doctor_runs_both_checks(tmp_path):
    names: list[str] = []
    doc = SimpleNamespace(vault_data=tmp_path, home=tmp_path, state_dir=tmp_path, engine_root=tmp_path)

    doctor_registry.environment_checks(SimpleNamespace(check_timers_armed=None), lambda name, *_a: names.append(name), doc)

    assert {"host.scheduled_run", "host.unit_override"} <= set(names)
