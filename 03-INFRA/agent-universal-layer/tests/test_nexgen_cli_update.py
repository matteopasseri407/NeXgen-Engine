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


def _package_under(tmp_path):
    """An npm global root with one scoped package and the script a running node would name."""
    root = tmp_path / "npm"
    package = root / "@openai" / "codex"
    script = package / "bin" / "codex.js"
    script.parent.mkdir(parents=True)
    script.write_text("// synthetic", encoding="utf-8")
    return root, script


def _npm_codex_answers(root, installed: dict, *, rollback: int = 0, broken_after_install: bool = False):
    def call(argv, *, timeout=60, clean_home=False):
        key = " ".join(str(word) for word in argv)
        if key.endswith("npm root -g"):
            return 0, str(root)
        if "npm ls -g --depth=0 --json @openai/codex" in key:
            return 0, json.dumps({"dependencies": {"@openai/codex": {"version": installed["version"]}}})
        if key.endswith("npm view @openai/codex version"):
            return 0, "0.175.1"
        if "install -g @openai/codex@0.175.1" in key:
            installed["version"] = "0.175.1"
            return 0, ""
        if "install -g @openai/codex@0.175.0" in key:
            installed["version"] = "0.175.0"
            return rollback, "rollback refused"
        if key.endswith("codex --version"):
            if broken_after_install and installed["version"] == "0.175.1":
                return 1, "broken"
            return 0, installed["version"]
        return 1, "not found"

    return call


def test_on_windows_an_in_use_cli_is_left_for_the_next_night(monkeypatch, tmp_path):
    from nexgen_core import folder_users

    root, script = _package_under(tmp_path)
    monkeypatch.setattr(agent_cli_update, "_which",
                        _which({"codex": "/usr/bin/codex", "npm": "/usr/bin/npm"}))
    installed = {"version": "0.175.0"}
    calls: list[str] = []
    call = _npm_codex_answers(root, installed)

    def remembering(argv, *, timeout=60, clean_home=False):
        calls.append(" ".join(str(word) for word in argv))
        return call(argv, timeout=timeout, clean_home=clean_home)

    result = agent_cli_update.run(only=("codex",), runner=remembering, windows=True,
                                  processes=[folder_users.Process(1, "node", (str(script),))])

    item = result["items"]["codex"]
    assert item["status"] == "in_use"
    assert item["before"] == "0.175.0" and item["after"] == "0.175.0"
    assert "in use" in item["why"] and "next night" in item["why"]
    assert not any("install -g" in call for call in calls)
    assert result["result"] == "ok"


def test_on_linux_and_macos_an_in_use_cli_is_still_updated_and_says_so(monkeypatch, tmp_path):
    from nexgen_core import folder_users

    root, script = _package_under(tmp_path)
    monkeypatch.setattr(agent_cli_update, "_which",
                        _which({"codex": "/usr/bin/codex", "npm": "/usr/bin/npm"}))
    installed = {"version": "0.175.0"}
    calls: list[str] = []
    call = _npm_codex_answers(root, installed)

    def remembering(argv, *, timeout=60, clean_home=False):
        calls.append(" ".join(str(word) for word in argv))
        return call(argv, timeout=timeout, clean_home=clean_home)

    result = agent_cli_update.run(only=("codex",), runner=remembering, windows=False,
                                  processes=[folder_users.Process(1, "node", (str(script),))])

    item = result["items"]["codex"]
    assert item["status"] == "updated"
    assert any("install -g @openai/codex@0.175.1" in call for call in calls)
    assert "in use" in item["why"]


def test_on_windows_antigravity_in_use_is_skipped_too(monkeypatch, tmp_path):
    from nexgen_core import folder_users

    binary = tmp_path / "agy"
    binary.write_text("old binary", encoding="utf-8")
    monkeypatch.setattr(agent_cli_update, "_which", _which({"agy": str(binary)}))
    calls: list[str] = []

    def call(argv, *, timeout=60, clean_home=False):
        calls.append(" ".join(str(word) for word in argv))
        if " ".join(str(word) for word in argv).endswith("--version"):
            return 0, "1.0.0"
        return 0, ""

    result = agent_cli_update.run(only=("antigravity",), runner=call, windows=True,
                                  processes=[folder_users.Process(2, "agy", (str(binary),))])

    assert result["items"]["antigravity"]["status"] == "in_use"
    assert not any(call.endswith("agy update") for call in calls)


def test_a_failed_install_whose_rollback_also_fails_is_broken(monkeypatch, tmp_path):
    root, _script = _package_under(tmp_path)
    monkeypatch.setattr(agent_cli_update, "_which",
                        _which({"codex": "/usr/bin/codex", "npm": "/usr/bin/npm"}))
    installed = {"version": "0.175.0"}

    result = agent_cli_update.run(only=("codex",), runner=_npm_codex_answers(
        root, installed, rollback=1, broken_after_install=True), windows=False, processes=[])

    item = result["items"]["codex"]
    assert item["status"] == "broken"
    assert item["package"] == "@openai/codex" and item["before"] == "0.175.0"
    assert result["result"] == "problems"


def test_a_dry_run_line_shows_the_installed_version_and_the_offered_one(monkeypatch, capsys, tmp_path):
    from types import SimpleNamespace

    from nexgen_core.cli import nightly_cmds

    payload = {
        "at": "2026-12-12T04:00:00Z", "result": "ok",
        "steps": {"cli": {"result": "ok", "items": {"codex": {
            "status": "would_update", "before": "0.175.0", "latest": "0.175.1", "after": "0.175.0"}}}},
    }
    monkeypatch.setattr(nightly_cmds.nightly, "run", lambda **_kwargs: payload)
    monkeypatch.setattr(nightly_cmds, "resolve_home", lambda: tmp_path)
    monkeypatch.setattr(nightly_cmds, "resolve_vault_data", lambda _home: tmp_path)

    assert nightly_cmds.cmd_run(SimpleNamespace(check=True, only=None, json=False)) == 0
    out = capsys.readouterr().out
    assert "codex: would_update (0.175.0 -> 0.175.1)" in out


def test_a_process_with_the_same_name_but_another_path_is_not_in_use(tmp_path):
    from nexgen_core import folder_users

    installed = {"binary": "/usr/bin/codex",
                 "package_root": str(tmp_path / "npm" / "@openai" / "codex")}

    assert not agent_cli_update._in_use(
        installed, [folder_users.Process(7, "codex", ("/somewhere/else/codex",))])


def test_the_in_use_line_has_an_italian_translation():
    from nexgen_core import i18n

    i18n.set_language("it")
    try:
        assert i18n.t("in use, retrying next night") == "in uso, riprovo la prossima notte"
    finally:
        i18n.set_language(None)


def test_an_in_use_cli_already_current_is_just_up_to_date(monkeypatch, tmp_path):
    from nexgen_core import folder_users
    from nexgen_core.cli import nightly_cmds

    root, script = _package_under(tmp_path)
    monkeypatch.setattr(agent_cli_update, "_which",
                        _which({"codex": "/usr/bin/codex", "npm": "/usr/bin/npm"}))
    installed = {"version": "0.175.1"}

    result = agent_cli_update.run(
        only=("codex",), runner=_npm_codex_answers(root, installed), windows=False,
        processes=[folder_users.Process(1, "node", (str(script),))])

    item = result["items"]["codex"]
    assert item["status"] == "up_to_date"
    assert item["why"] == ""
    line = nightly_cmds._cli_lines({"items": {"codex": item}})[0]
    assert "->" not in line and "in use" not in line


def test_a_dry_run_for_a_self_updating_cli_says_it_cannot_check(monkeypatch, tmp_path):
    from nexgen_core.cli import nightly_cmds

    binary = tmp_path / "agy"
    binary.write_text("binary", encoding="utf-8")
    monkeypatch.setattr(agent_cli_update, "_which", _which({"agy": str(binary)}))

    def call(argv, *, timeout=60, clean_home=False):
        return (0, "1.5.28") if " ".join(str(word) for word in argv).endswith("--version") else (1, "")

    result = agent_cli_update.run(only=("antigravity",), check=True, runner=call,
                                  windows=False, processes=[])

    item = result["items"]["antigravity"]
    assert item["status"] == "unverifiable"
    assert item["latest"] is None
    assert "not verifiable" in item["why"]
    line = nightly_cmds._cli_lines({"items": {"antigravity": item}})[0]
    assert "->" not in line
    assert "not verifiable" in line


def test_the_unverifiable_line_has_an_italian_translation():
    from nexgen_core import i18n

    i18n.set_language("it")
    try:
        assert i18n.t("not verifiable, it updates itself at the next night") == \
            "non verificabile, si aggiorna da sé alla prossima notte"
    finally:
        i18n.set_language(None)
