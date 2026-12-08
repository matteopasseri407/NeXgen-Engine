"""The doctor does not call Codex's save reminders fine while Codex would skip them.

A fake Codex home: hooks.json as the engine writes it, and config.toml carrying (or not) the hash Codex
records under `[hooks.state]` when a person accepts a hook in `/hooks`.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import REAL_VAULT
from nexgen_core.checks.save_reminder_checks import check_save_reminders
from nexgen_core.report import Severity
from nexgen_core.runtimes.codex import CodexRuntime
from nexgen_core.save_reminders import ReminderSettings

HOOKS = REAL_VAULT / "03-INFRA" / "agent-universal-layer" / "hooks"
ON = ReminderSettings()


@pytest.fixture(autouse=True)
def _only_codex(monkeypatch, tmp_path):
    import nexgen_core.i18n as i18n

    i18n.set_language("en")
    for module in ("claude", "opencode", "antigravity"):
        monkeypatch.setattr(f"nexgen_core.runtimes.{module}.shutil.which", lambda *_a, **_k: None)
    monkeypatch.setattr("nexgen_core.runtimes.codex.shutil.which", lambda name: f"/fake/{name}")
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("CODEX_HOME", raising=False)
    yield
    i18n.set_language(None)


def _home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    return home


def _accept(home: Path, hashes: dict[str, str]) -> None:
    """What Codex writes: one table per accepted hook, keyed by file, event and position."""
    source = str(home / ".codex" / "hooks.json")
    tables = [f"[hooks.state.'{source}:{event}:0:0']\ntrusted_hash = \"{value}\"\n" for event, value in hashes.items()]
    (home / ".codex" / "config.toml").write_text("\n".join(tables), encoding="utf-8")


def _line(home: Path, tmp_path: Path):
    return {o.id: o for o in check_save_reminders(home, tmp_path / "vault")}


def test_registered_but_never_accepted_is_a_warning_that_says_what_to_do(tmp_path):
    home = _home(tmp_path)
    CodexRuntime().install_save_reminders(home, HOOKS, ON)

    outcomes = _line(home, tmp_path)

    line = outcomes["save_reminders.codex"]
    assert line.severity is Severity.WARN
    assert "PreCompact" in line.message and "Stop" in line.message and "/hooks" in line.action
    assert "codex" in outcomes["save_reminders.session_end"].message


def test_accepted_by_codex_is_fine_and_one_missing_acceptance_is_named_alone(tmp_path):
    home = _home(tmp_path)
    CodexRuntime().install_save_reminders(home, HOOKS, ON)
    _accept(home, {"stop": "sha256:one"})
    assert CodexRuntime().untrusted_reminders(home) == ("PreCompact",)

    _accept(home, {"stop": "sha256:one", "pre_compact": "sha256:two"})

    assert _line(home, tmp_path)["save_reminders.codex"].severity is Severity.OK
    assert CodexRuntime().untrusted_reminders(home) == ()


def test_a_hash_left_at_that_position_by_a_removed_hook_is_not_an_acceptance(tmp_path):
    home = _home(tmp_path)
    _accept(home, {"stop": "sha256:old", "pre_compact": "sha256:old"})
    rt = CodexRuntime()
    rt.install_save_reminders(home, HOOKS, ON)
    rt.install_save_reminders(home, HOOKS, ON)  # a later cycle must not adopt that hash as consent

    assert rt.untrusted_reminders(home) == ("PreCompact", "Stop")

    _accept(home, {"stop": "sha256:new", "pre_compact": "sha256:newer"})
    assert rt.untrusted_reminders(home) == ()


def test_hooks_registered_before_the_engine_kept_a_memory_are_taken_at_codex_word(tmp_path):
    home = _home(tmp_path)
    script = home / ".codex" / "nexgen-save-reminder.mjs"
    hooks = {event: [{"hooks": [{"type": "command", "command": f'node "{script}" codex {arg}', "timeout": 10}]}]
             for event, arg in (("PreCompact", "precompact"), ("Stop", "stop"))}
    (home / ".codex" / "hooks.json").write_text(json.dumps({"hooks": hooks}), encoding="utf-8")
    _accept(home, {"stop": "sha256:one", "pre_compact": "sha256:two"})
    rt = CodexRuntime()

    rt.install_save_reminders(home, HOOKS, ON)

    assert rt.untrusted_reminders(home) == ()
