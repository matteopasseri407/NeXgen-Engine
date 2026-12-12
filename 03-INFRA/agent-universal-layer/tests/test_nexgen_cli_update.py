"""Updating the agent CLIs from the nightly pass: how each one is installed, and the way back.

The engine used to leave Claude Code, Codex, OpenCode, Antigravity and Gemini to their own
updaters, so a machine that runs them unattended never knew whether they still answered.
Here every case is built on fake commands: no real npm, no real CLI, no network.
"""
from __future__ import annotations

import json

from nexgen_core import agent_cli_update


class Fake:
    """A command runner keyed by the joined argument vector, remembering every call."""

    def __init__(self, answers: dict[str, tuple[int, str]]):
        self.answers = answers
        self.calls: list[list[str]] = []

    def __call__(self, argv, *, timeout=60, clean_home=False):
        self.calls.append([str(word) for word in argv])
        key = " ".join(str(word) for word in argv)
        for pattern, answer in self.answers.items():
            if pattern in key:
                return answer
        return 1, "not found"


def _which(installed: dict[str, str]):
    return lambda name: installed.get(name)


def test_an_npm_cli_is_updated_and_verified(monkeypatch):
    monkeypatch.setattr(agent_cli_update, "_which",
                        _which({"claude": "/usr/bin/claude", "npm": "/usr/bin/npm"}))
    fake = Fake({
        "npm ls -g --depth=0 --json @anthropic-ai/claude-code": (
            0, json.dumps({"dependencies": {"@anthropic-ai/claude-code": {"version": "1.0.0"}}})),
        "npm view @anthropic-ai/claude-code version": (0, "1.1.0"),
        "npm install -g @anthropic-ai/claude-code@1.1.0": (0, "added 1 package"),
        "claude --version": (0, "1.1.0 (Claude Code)"),
    })
    # After the install npm reports the new version.
    original = fake.__call__

    def call(argv, *, timeout=60, clean_home=False):
        answer = original(argv, timeout=timeout, clean_home=clean_home)
        if "npm ls" in " ".join(argv):
            answer = (0, json.dumps({"dependencies": {"@anthropic-ai/claude-code": {
                "version": "1.1.0" if any("install" in " ".join(c) for c in fake.calls) else "1.0.0"}}}))
        return answer

    result = agent_cli_update.run(only=("claude",), runner=call)

    item = result["items"]["claude"]
    assert item["before"] == "1.0.0" and item["latest"] == "1.1.0" and item["after"] == "1.1.0"
    assert item["status"] == "updated"
    assert any("install -g @anthropic-ai/claude-code@1.1.0" in " ".join(call) for call in fake.calls)
    assert result["result"] == "ok"


def test_a_broken_update_goes_back_to_the_version_that_worked(monkeypatch):
    monkeypatch.setattr(agent_cli_update, "_which",
                        _which({"claude": "/usr/bin/claude", "npm": "/usr/bin/npm"}))
    installed = {"version": "1.0.0"}
    answers = {
        "npm ls -g --depth=0 --json @anthropic-ai/claude-code": lambda: (
            0, json.dumps({"dependencies": {"@anthropic-ai/claude-code": {"version": installed["version"]}}})),
        "npm view @anthropic-ai/claude-code version": lambda: (0, "1.1.0"),
        "npm install -g @anthropic-ai/claude-code@1.1.0": lambda: (installed.update(version="1.1.0"), (0, ""))[1],
        "npm install -g @anthropic-ai/claude-code@1.0.0": lambda: (installed.update(version="1.0.0"), (0, ""))[1],
        "claude --version": lambda: ((0, "1.0.0 (Claude Code)") if installed["version"] == "1.0.0"
                                     else (1, "broken")),
    }
    fake = Fake({})

    def call(argv, *, timeout=60, clean_home=False):
        fake.calls.append([str(word) for word in argv])
        key = " ".join(str(word) for word in argv)
        for pattern, answer in answers.items():
            if pattern in key:
                return answer()
        return 1, "not found"

    result = agent_cli_update.run(only=("claude",), runner=call)

    item = result["items"]["claude"]
    assert item["status"] == "rolled_back"
    assert item["after"] == "1.0.0"
    assert any("install -g @anthropic-ai/claude-code@1.0.0" in " ".join(c) for c in fake.calls)
    assert result["result"] == "problems"


def test_one_broken_cli_does_not_stop_the_others(monkeypatch):
    monkeypatch.setattr(agent_cli_update, "_which",
                        _which({"codex": "/usr/bin/codex", "opencode": "/usr/bin/opencode",
                                "npm": "/usr/bin/npm"}))
    fake = Fake({
        "npm ls -g --depth=0 --json @openai/codex": (1, ""),
        "codex --version": (1, "cannot start"),
        "npm ls -g --depth=0 --json @opencode/cli": (
            0, json.dumps({"dependencies": {"@opencode/cli": {"version": "2.0.0"}}})),
        "npm view @opencode/cli version": (0, "2.0.0"),
        "opencode --version": (0, "2.0.0"),
    })

    result = agent_cli_update.run(only=("codex", "opencode"), runner=fake)

    assert result["items"]["codex"]["status"] == "skipped"
    assert result["items"]["opencode"]["status"] == "up_to_date"
    assert set(result["items"]) == {"codex", "opencode"}


def test_check_mode_changes_nothing(monkeypatch):
    monkeypatch.setattr(agent_cli_update, "_which",
                        _which({"claude": "/usr/bin/claude", "npm": "/usr/bin/npm"}))
    fake = Fake({
        "npm ls -g --depth=0 --json @anthropic-ai/claude-code": (
            0, json.dumps({"dependencies": {"@anthropic-ai/claude-code": {"version": "1.0.0"}}})),
        "npm view @anthropic-ai/claude-code version": (0, "1.1.0"),
        "claude --version": (0, "1.0.0 (Claude Code)"),
    })

    result = agent_cli_update.run(only=("claude",), check=True, runner=fake)

    assert result["items"]["claude"]["status"] == "would_update"
    assert not any("install -g" in " ".join(call) for call in fake.calls)


def test_a_native_install_is_reported_with_its_own_command(monkeypatch):
    monkeypatch.setattr(agent_cli_update, "_which",
                        _which({"codex": "/opt/homebrew/bin/codex", "npm": "/usr/bin/npm"}))
    fake = Fake({
        "npm ls -g --depth=0 --json @openai/codex": (1, ""),
        "codex --version": (0, "0.9.0"),
    })

    result = agent_cli_update.run(only=("codex",), runner=fake)

    item = result["items"]["codex"]
    assert item["status"] == "skipped"
    assert item["method"] == "package-manager"
    assert "brew upgrade" in item["why"]


def test_antigravity_is_updated_by_its_own_updater_and_restored_when_it_breaks(monkeypatch, tmp_path):
    binary = tmp_path / "agy"
    binary.write_text("old binary", encoding="utf-8")
    monkeypatch.setattr(agent_cli_update, "_which", _which({"agy": str(binary)}))

    def call(argv, *, timeout=60, clean_home=False):
        key = " ".join(str(word) for word in argv)
        if key.endswith("--version"):
            return 0, "1.0.0"
        if key.endswith("agy update"):
            binary.write_text("broken binary", encoding="utf-8")
            return 1, "update failed"
        return 1, "not found"

    result = agent_cli_update.run(only=("antigravity",), runner=call)

    item = result["items"]["antigravity"]
    assert item["status"] == "rolled_back"
    assert binary.read_text(encoding="utf-8") == "old binary"
