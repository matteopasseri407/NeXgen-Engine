"""Who picks `headless` by itself: a Linux without a screen, at `init` and when coming from 3.4.0, and nobody else."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import bootstrap, browser_mode, guard, i18n, mcp_state  # noqa: E402
from nexgen_core.first_run_report import Report  # noqa: E402
from nexgen_core.guard_result import GuardMode  # noqa: E402

MANIFEST = """schema_version: 2
servers:
  playwright:
    command: npx
    args: ["-y", "@playwright/mcp@0.0.86", "--extension"]
"""
OLD_LAUNCHER = "#!/usr/bin/env sh\n# NeXgen Engine — auto-generated, do not edit by hand.\n"


@pytest.fixture
def env(tmp_path, monkeypatch):
    folder = tmp_path / "vault" / "03-INFRA" / "agent-universal-layer" / "mcp"
    folder.mkdir(parents=True)
    (folder / "manifest.yaml").write_text(MANIFEST, encoding="utf-8")
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(browser_mode, "headless_linux", lambda: True)
    i18n.set_language("en")
    yield tmp_path
    i18n.set_language(None)


def _from_3_4_0(env: Path) -> Path:
    launcher = env / "home" / ".local" / "bin" / "agent-chrome"
    launcher.parent.mkdir(parents=True)
    launcher.write_text(OLD_LAUNCHER, encoding="utf-8")
    return launcher


def test_headless_linux_is_a_linux_with_neither_display(monkeypatch):
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    assert browser_mode.headless_linux() is True
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert browser_mode.headless_linux() is False
    monkeypatch.delenv("WAYLAND_DISPLAY")
    monkeypatch.setattr(sys, "platform", "win32")
    assert browser_mode.headless_linux() is False


def test_it_picks_headless_once_and_says_so_in_one_line(env):
    line = browser_mode.choose_headless(env / "vault")

    assert line and "\n" not in line and "nexgen browser mode" in line and "install-browser chromium" in line
    assert browser_mode.mode() == "headless"
    assert browser_mode.choose_headless(env / "vault") is None


def test_a_choice_already_made_is_never_overwritten(env):
    browser_mode.record("extension")

    assert browser_mode.choose_headless(env / "vault") is None and browser_mode.mode() == "extension"


def test_a_machine_with_a_screen_or_a_switched_off_server_records_nothing(env, monkeypatch):
    mcp_state.save_mcp_state({"servers": {"playwright": {"enabled": False}}})
    assert browser_mode.choose_headless(env / "vault") is None
    mcp_state.mcp_state_path().unlink()
    monkeypatch.setattr(browser_mode, "headless_linux", lambda: False)
    assert browser_mode.choose_headless(env / "vault") is None
    assert browser_mode.recorded() is None


def test_only_the_trace_of_3_4_0_makes_an_upgrade(env):
    assert browser_mode.choose_on_upgrade(env / "vault", env / "home") == []
    launcher = _from_3_4_0(env)
    launcher.write_text("#!/bin/sh\necho mine\n", encoding="utf-8")
    assert browser_mode.choose_on_upgrade(env / "vault", env / "home") == []
    launcher.write_text(OLD_LAUNCHER, encoding="utf-8")
    assert len(browser_mode.choose_on_upgrade(env / "vault", env / "home")) == 1
    assert browser_mode.mode(env / "home") == "headless"


@pytest.mark.parametrize("mode,expected", [(GuardMode.APPLY, "headless"), (GuardMode.GUARD, "extension")])
def test_only_an_apply_chooses_never_the_timer(env, monkeypatch, mode, expected):
    _from_3_4_0(env)
    runner = guard.GuardRunner(vault_data=env / "vault", home=env / "home")
    monkeypatch.setattr(guard, "resolve_remotes", lambda vault: ("local", []))
    monkeypatch.setattr(guard, "get_current_branch", lambda vault: "main")
    for name in ("_phase_git", "_phase_preflight", "_phase_liveness"):
        monkeypatch.setattr(runner, name, lambda *a: None)
    monkeypatch.setattr(runner, "_run_phases", lambda *a: [])

    result = runner._run_locked(mode, False, False, mode == GuardMode.GUARD, [])

    assert browser_mode.mode(env / "home") == expected
    assert any("headless" in action for action in result.actions_taken) is (expected == "headless")


def test_init_records_it_before_the_first_alignment(env, monkeypatch):
    seen: list[str] = []
    for name in ("write_user_profile", "write_remotes", "commit_setup"):
        monkeypatch.setattr(bootstrap, name, lambda *a, **k: (True, "done"))
    monkeypatch.setattr(bootstrap, "seed_skill_manifest", lambda root: (True, "done"))
    monkeypatch.setattr(bootstrap, "install_launchers", lambda root: "")
    monkeypatch.setattr(bootstrap, "align_now", lambda: (seen.append(browser_mode.mode()) or True, "aligned"))
    report = Report()

    bootstrap._apply_setup(env / "vault", profile="MINIMAL", clis=[],
                           c=dict.fromkeys(("bold", "cyan", "green", "red", "reset"), ""), report=report)

    assert seen == ["headless"]
    assert [step["id"] for step in report.done].count("browser") == 1
