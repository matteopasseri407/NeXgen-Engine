"""The optional night pass: the order it runs, what it remembers, and how it is turned on.

Off by default. One command installs the timer, another removes it, and the doctor reads the
last run so a failed or undone update is not silent. The model is never called here.
"""
from __future__ import annotations

import json
import subprocess

from nexgen_core import nightly, nightly_schedule, scheduler
from nexgen_core.checks import nightly_checks
from nexgen_core.report import Severity


def _fake_steps(monkeypatch, order: list[str], statuses: dict[str, dict]):
    def cli(*_args, **_kwargs):
        order.append("cli")
        return statuses["cli"]

    def orca(*_args, **_kwargs):
        order.append("orca")
        return statuses["orca"]

    def dream(*_args, **_kwargs):
        order.append("dream")
        return statuses["dream"]

    monkeypatch.setattr(nightly.agent_cli_update, "run", cli)
    monkeypatch.setattr(nightly.orca_server_update, "run", orca)
    monkeypatch.setattr(nightly, "_run_dream", dream)


def test_the_pass_runs_the_clis_then_orca_then_dreaming_and_keeps_the_result(tmp_path, monkeypatch):
    order: list[str] = []
    _fake_steps(monkeypatch, order, {
        "cli": {"result": "ok", "items": {"claude": {"status": "updated"}}},
        "orca": {"status": "updated", "before": "1.2.3", "latest": "1.3.0"},
        "dream": {"status": "proposed", "proposal": "abc"},
    })

    result = nightly.run(home=tmp_path, state_dir=tmp_path / "state")

    assert order == ["cli", "orca", "dream"]
    assert result["result"] == "ok"
    record = json.loads((tmp_path / "state" / "nightly.json").read_text(encoding="utf-8"))
    assert record["last"]["steps"]["orca"]["status"] == "updated"


def test_a_dry_run_calls_nothing_that_changes_and_writes_no_record(tmp_path, monkeypatch):
    order: list[str] = []
    _fake_steps(monkeypatch, order, {
        "cli": {"result": "ok", "items": {}},
        "orca": {"status": "would_update"},
        "dream": {"status": "would_propose"},
    })

    nightly.run(home=tmp_path, state_dir=tmp_path / "state", check=True)

    assert order == ["cli", "orca", "dream"]
    assert not (tmp_path / "state" / "nightly.json").exists()


def test_a_rolled_back_update_makes_the_pass_a_problem(tmp_path, monkeypatch):
    _fake_steps(monkeypatch, [], {
        "cli": {"result": "ok", "items": {}},
        "orca": {"status": "rolled_back", "why": "runtime not ready"},
        "dream": {"status": "nothing"},
    })

    result = nightly.run(home=tmp_path, state_dir=tmp_path / "state")

    assert result["result"] == "problems"


def test_the_doctor_names_an_undone_nightly_update_with_one_command(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    (state / "nightly.json").write_text(json.dumps({
        "enabled": True,
        "last": {"at": "2026-12-12T04:00:00Z", "result": "problems",
                 "steps": {"cli": {"result": "ok", "items": {}},
                           "orca": {"status": "rolled_back", "why": "runtime not ready"},
                           "dream": {"status": "nothing"}}},
    }), encoding="utf-8")

    outcome = nightly_checks.check_nightly(state)

    assert outcome is not None
    assert outcome.severity is Severity.WARN
    assert outcome.shown is True
    assert "Orca" in outcome.message and "nexgen nightly" in outcome.action


def test_the_doctor_is_quiet_after_a_good_pass(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    (state / "nightly.json").write_text(json.dumps({
        "enabled": True,
        "last": {"at": "2026-12-12T04:00:00Z", "result": "ok",
                 "steps": {"cli": {"result": "ok", "items": {}}, "orca": {"status": "up_to_date"},
                           "dream": {"status": "nothing"}}},
    }), encoding="utf-8")

    assert nightly_checks.check_nightly(state).severity is Severity.OK


def test_the_nightly_units_name_a_command_the_cli_accepts(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    (home / ".local" / "bin" / "nexgen").write_text("synthetic", encoding="utf-8")
    monkeypatch.setattr(scheduler, "_host_mutations_disabled", lambda: False)
    monkeypatch.setattr(nightly_schedule.sys, "platform", "linux")
    monkeypatch.setattr(nightly_schedule.scheduler, "_resolve_cmd", lambda _name: "systemctl")
    calls: list[list[str]] = []

    def run(args, **_kwargs):
        calls.append([str(word) for word in args])
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(nightly_schedule.scheduler, "_run_external", run)

    ok, message = nightly_schedule.enable(home=home, engine_root=tmp_path, vault_data=tmp_path, vault=tmp_path,
                                          log=lambda _m: None)

    assert ok, message
    service = (home / ".config" / "systemd" / "user" / "nexgen-nightly.service").read_text(encoding="utf-8")
    timer = (home / ".config" / "systemd" / "user" / "nexgen-nightly.timer").read_text(encoding="utf-8")
    assert "nexgen nightly run" in service
    assert "OnCalendar=*-*-* 04:00:00" in timer
    assert any("enable" in call and "nexgen-nightly.timer" in call for call in calls)


def test_turning_the_nightly_pass_off_removes_its_units(tmp_path, monkeypatch):
    home = tmp_path / "home"
    unit_dir = home / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True)
    (unit_dir / "nexgen-nightly.service").write_text("synthetic", encoding="utf-8")
    (unit_dir / "nexgen-nightly.timer").write_text("synthetic", encoding="utf-8")
    monkeypatch.setattr(scheduler, "_host_mutations_disabled", lambda: False)
    monkeypatch.setattr(nightly_schedule.sys, "platform", "linux")
    monkeypatch.setattr(nightly_schedule.scheduler, "_resolve_cmd", lambda _name: "systemctl")
    calls: list[list[str]] = []

    def run(args, **_kwargs):
        calls.append([str(word) for word in args])
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(nightly_schedule.scheduler, "_run_external", run)

    ok, _message = nightly_schedule.disable(home=home, log=lambda _m: None)

    assert ok
    assert not (unit_dir / "nexgen-nightly.timer").exists()
    assert any("disable" in call for call in calls)


def test_turning_the_pass_on_reports_an_unsupported_platform_without_pretending(tmp_path, monkeypatch):
    monkeypatch.setattr(nightly_schedule.sys, "platform", "darwin")
    monkeypatch.setattr(scheduler, "_host_mutations_disabled", lambda: False)

    ok, message = nightly_schedule.enable(home=tmp_path, engine_root=tmp_path, vault_data=tmp_path,
                                          vault=tmp_path, log=lambda _m: None)

    assert ok is False
    assert "Linux" in message and "Windows" in message


def test_an_in_use_cli_is_not_a_problem_for_the_doctor(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    (state / "nightly.json").write_text(json.dumps({
        "enabled": True,
        "last": {"at": "2026-12-12T04:00:00Z", "result": "ok",
                 "steps": {"cli": {"result": "ok", "items": {"codex": {"status": "in_use"}}},
                           "orca": {"status": "up_to_date"}, "dream": {"status": "nothing"}}},
    }), encoding="utf-8")

    assert nightly_checks.check_nightly(state).severity is Severity.OK


def test_the_doctor_names_the_command_that_repairs_a_broken_cli(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    (state / "nightly.json").write_text(json.dumps({
        "enabled": True,
        "last": {"at": "2026-12-12T04:00:00Z", "result": "problems",
                 "steps": {"cli": {"result": "problems", "items": {"codex": {
                     "status": "broken", "package": "@openai/codex", "before": "0.175.0",
                     "why": "the update failed and the previous version could not be restored"}}},
                     "orca": {"status": "up_to_date"}, "dream": {"status": "nothing"}}},
    }), encoding="utf-8")

    outcome = nightly_checks.check_nightly(state)

    assert outcome.severity is Severity.WARN
    assert "codex" in outcome.message
    assert "npm install -g @openai/codex@0.175.0" in outcome.action
