"""A machine that ran OpenClaw under 3.x: the sync takes back what the engine had put there.

3.4.0 left an hourly job that runs a removed verb and a plugin that calls removed commands. Every test runs
on a fake home with a fake `openclaw`: no real OpenClaw is ever started.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n, retired_leftovers, retired_openclaw  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks import retired_leftover_checks  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import Severity  # noqa: E402 - sys.path shim for cloned checkout

JOB = {"id": "job-1", "name": "nexgen-context-guard", "declarationKey": "nexgen:context-guard"}
MINE = {"id": "job-2", "name": "my own backup"}


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


class FakeOpenClaw:
    """Answers `cron list` and `cron rm` the way the CLI does, and remembers what it was asked."""

    def __init__(self, jobs: list[dict], list_code: int = 0) -> None:
        self.jobs = list(jobs)
        self.list_code = list_code
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str]) -> subprocess.CompletedProcess:
        self.calls.append(argv[1:])
        if argv[1:3] == ["cron", "list"]:
            return subprocess.CompletedProcess(argv, self.list_code, json.dumps({"jobs": self.jobs}), "")
        if argv[1:3] == ["cron", "rm"]:
            self.jobs = [job for job in self.jobs if job["id"] != argv[3]]
            return subprocess.CompletedProcess(argv, 0, "", "")
        raise AssertionError(f"unexpected call {argv}")


def _which(name: str) -> str | None:
    return "/fake/openclaw" if name == "openclaw" else None


def _install_3x(home: Path, manifest: dict | None = None) -> Path:
    """What 3.4.0 left behind: the plugin folder and its two entries in openclaw.json."""
    plugin = home / ".openclaw" / "extensions" / "nexgen"
    plugin.mkdir(parents=True)
    (plugin / "openclaw.plugin.json").write_text(
        json.dumps(manifest or {"id": "nexgen", "name": "NeXgen"}), encoding="utf-8")
    (plugin / "index.mjs").write_text("export default {}\n", encoding="utf-8")
    (home / ".openclaw" / "openclaw.json").write_text(json.dumps({
        "plugins": {"allow": ["nexgen", "telegram"],
                    "entries": {"nexgen": {"enabled": True}, "telegram": {"enabled": True}}},
        "gateway": {"port": 18789},
    }), encoding="utf-8")
    return plugin


def _config(home: Path) -> dict:
    return json.loads((home / ".openclaw" / "openclaw.json").read_text(encoding="utf-8"))


def test_the_job_the_entries_and_the_plugin_go_and_the_rest_stays(tmp_path):
    plugin = _install_3x(tmp_path)
    cli = FakeOpenClaw([JOB, MINE])
    said: list[str] = []

    retired_openclaw.retire(tmp_path, tmp_path / "state", said.append, run=cli, which=_which)

    assert cli.jobs == [MINE]
    assert ["cron", "rm", "job-1"] in cli.calls
    assert not plugin.exists()
    assert _config(tmp_path) == {
        "plugins": {"allow": ["telegram"], "entries": {"telegram": {"enabled": True}}},
        "gateway": {"port": 18789},
    }
    assert list((tmp_path / ".openclaw").glob("openclaw.json.pre-retire-*"))
    assert said
    assert retired_leftover_checks.check_openclaw_leftovers(tmp_path, tmp_path / "state").severity == Severity.OK


def test_a_second_run_asks_nothing_and_changes_nothing(tmp_path):
    _install_3x(tmp_path)
    cli = FakeOpenClaw([JOB])
    retired_openclaw.retire(tmp_path, tmp_path / "state", lambda _line: None, run=cli, which=_which)
    asked, said = len(cli.calls), []

    retired_openclaw.retire(tmp_path, tmp_path / "state", said.append, run=cli, which=_which)

    assert len(cli.calls) == asked
    assert said == []


def test_a_plugin_folder_that_is_not_ours_is_left_with_its_entries(tmp_path):
    plugin = _install_3x(tmp_path, manifest={"id": "nexgen", "name": "Somebody else's next-gen"})

    retired_openclaw.retire(tmp_path, tmp_path / "state", lambda _line: None, run=FakeOpenClaw([]), which=_which)

    assert plugin.is_dir()
    assert "nexgen" in _config(tmp_path)["plugins"]["entries"]
    outcome = retired_leftover_checks.check_openclaw_leftovers(tmp_path, tmp_path / "state")
    assert outcome.severity == Severity.WARN
    assert str(plugin) in outcome.message


def test_without_the_openclaw_command_the_doctor_says_how_to_remove_the_job(tmp_path):
    _install_3x(tmp_path)

    retired_openclaw.retire(tmp_path, tmp_path / "state", lambda _line: None,
                            run=FakeOpenClaw([JOB]), which=lambda _name: None)

    outcome = retired_leftover_checks.check_openclaw_leftovers(tmp_path, tmp_path / "state")
    assert outcome.severity == Severity.WARN
    assert "openclaw cron rm" in outcome.action


def test_a_scheduler_that_does_not_answer_is_asked_again_next_time(tmp_path):
    _install_3x(tmp_path)
    retired_openclaw.retire(tmp_path, tmp_path / "state", lambda _line: None,
                            run=FakeOpenClaw([JOB], list_code=1), which=_which)
    cli = FakeOpenClaw([JOB])

    retired_openclaw.retire(tmp_path, tmp_path / "state", lambda _line: None, run=cli, which=_which)

    assert cli.jobs == []


def test_a_configuration_it_cannot_read_keeps_the_plugin_it_names(tmp_path):
    plugin = _install_3x(tmp_path)
    (tmp_path / ".openclaw" / "openclaw.json").write_text("{ // json5\n plugins: {} }", encoding="utf-8")

    retired_openclaw.retire(tmp_path, tmp_path / "state", lambda _line: None, run=FakeOpenClaw([]), which=_which)

    assert plugin.is_dir()
    assert retired_leftover_checks.check_openclaw_leftovers(
        tmp_path, tmp_path / "state").severity == Severity.WARN


def test_a_machine_without_openclaw_is_not_touched_and_gets_no_line(tmp_path):
    cli = FakeOpenClaw([])

    retired_openclaw.retire(tmp_path, tmp_path / "state", lambda _line: None, run=cli, which=lambda _name: None)

    assert cli.calls == []
    assert not (tmp_path / "state").exists()
    assert retired_leftover_checks.check_openclaw_leftovers(tmp_path, tmp_path / "state") is None


def test_the_sync_runs_the_retirement(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(retired_openclaw, "retire", lambda home, state, log: seen.append((home, state)))

    retired_leftovers.retire(tmp_path, tmp_path / "state", lambda _line: None)

    assert seen == [(tmp_path, tmp_path / "state")]
