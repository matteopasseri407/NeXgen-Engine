"""The optional night pass: its run order, record and remaining CLI options.

The engine only runs the pass on request. The model is never called here.
"""
from __future__ import annotations

import argparse
import json

from nexgen_core import nightly
from nexgen_core.cli import nightly_cmds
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


def test_a_run_drops_the_retired_scheduler_flag(tmp_path, monkeypatch):
    state = tmp_path / "state"
    state.mkdir()
    (state / "nightly.json").write_text(json.dumps({"enabled": True}), encoding="utf-8")
    _fake_steps(monkeypatch, [], {
        "cli": {"result": "ok", "items": {}},
        "orca": {"status": "up_to_date"},
        "dream": {"status": "nothing"},
    })

    nightly.run(home=tmp_path, state_dir=state)

    assert "enabled" not in json.loads((state / "nightly.json").read_text(encoding="utf-8"))


def test_nightly_cli_keeps_run_options_and_removes_scheduler_verbs():
    parser = argparse.ArgumentParser()
    groups = parser.add_subparsers()
    nightly_cmds.register(groups)

    args = parser.parse_args(["nightly", "run", "--only", "cli", "--only", "dream", "--json"])

    assert args.nightly_command == "run"
    assert args.only == ["cli", "dream"] and args.json
    for verb in ("on", "off", "status"):
        try:
            parser.parse_args(["nightly", verb])
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError(f"nightly {verb} should no longer be registered")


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
