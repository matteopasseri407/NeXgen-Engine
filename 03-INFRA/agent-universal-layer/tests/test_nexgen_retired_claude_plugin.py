"""3.x could install Claude Code's guard, servers and skills as one plugin; 4.0 writes them the classic way again.

A plugin left installed registers all three twice. Fake home, fake `claude`: the real one is never started.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n, retired_claude_plugin  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks import retired_leftover_checks  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import Severity  # noqa: E402 - sys.path shim for cloned checkout


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _plugin_3x(state: Path) -> Path:
    root = state / "plugins" / "claude"
    root.mkdir(parents=True)
    (root / ".nexgen-install.json").write_text(
        json.dumps({"digest": "abc", "plugin": "nexgen@nexgen-engine"}), encoding="utf-8")
    return root


class FakeClaude:
    def __init__(self, code: int = 0) -> None:
        self.code, self.calls = code, []

    def __call__(self, argv: list[str]) -> subprocess.CompletedProcess:
        self.calls.append(argv[1:])
        return subprocess.CompletedProcess(argv, self.code, "", "")


def _retire(tmp_path, run, which=lambda _name: "/fake/claude", said=None):
    retired_claude_plugin.retire(tmp_path / "home", tmp_path / "state",
                                 (said if said is not None else []).append, run=run, which=which)


def test_the_plugin_and_its_marketplace_are_removed_through_claude(tmp_path):
    root, cli = _plugin_3x(tmp_path / "state"), FakeClaude()

    _retire(tmp_path, cli)

    assert cli.calls == [["plugin", "uninstall", "nexgen@nexgen-engine", "--scope", "user"],
                         ["plugin", "marketplace", "remove", "nexgen-engine"]]
    assert not root.exists()
    _retire(tmp_path, cli)
    assert len(cli.calls) == 2, "a clean machine is not asked again"


def test_a_machine_that_never_had_it_is_not_asked(tmp_path):
    cli = FakeClaude()

    _retire(tmp_path, cli)

    assert cli.calls == []
    assert retired_leftover_checks.check_claude_plugin(tmp_path / "state") is None


def test_a_refusal_keeps_the_record_and_the_doctor_gives_the_commands(tmp_path):
    root = _plugin_3x(tmp_path / "state")
    registry = tmp_path / "home" / ".claude" / "plugins"
    registry.mkdir(parents=True)
    (registry / "installed_plugins.json").write_text('{"nexgen@nexgen-engine": {}}', encoding="utf-8")

    _retire(tmp_path, FakeClaude(code=1))

    assert root.is_dir()
    outcome = retired_leftover_checks.check_claude_plugin(tmp_path / "state")
    assert outcome.severity == Severity.WARN
    assert "claude plugin uninstall nexgen@nexgen-engine" in outcome.action


def test_already_removed_by_hand_is_not_a_failure(tmp_path):
    root = _plugin_3x(tmp_path / "state")

    _retire(tmp_path, FakeClaude(code=1))

    assert not root.exists()


def test_without_the_claude_command_everything_stays_for_the_doctor(tmp_path):
    root = _plugin_3x(tmp_path / "state")

    _retire(tmp_path, FakeClaude(), which=lambda _name: None)

    assert root.is_dir()
