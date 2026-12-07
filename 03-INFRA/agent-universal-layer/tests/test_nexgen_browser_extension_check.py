"""The doctor reminds a machine with a screen to install the Playwright Extension once, and only then.

The browser server attaches to the person's own Chrome. The token is optional (it saves approving every time),
so a missing one is a reminder, and the check looks for the name, never the value. No test reads the real
registry, the real secrets deposit or the real home: every place the name could live is replaced here.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import browser_mode, i18n  # noqa: E402
from nexgen_core.checks import desktop_checks, security_checks  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402

TOKEN = desktop_checks.EXTENSION_TOKEN
MANIFEST = "03-INFRA/agent-universal-layer/mcp/manifest.yaml"


def _vault(tmp_path: Path, server: str | None = "    transport: stdio\n    command: npx\n    args: [x]\n") -> Path:
    path = tmp_path / "vault" / MANIFEST
    path.parent.mkdir(parents=True)
    body = f"servers:\n  playwright:\n{server}" if server is not None else "servers: {}\n"
    path.write_text(body, encoding="utf-8")
    return tmp_path / "vault"


@pytest.fixture(autouse=True)
def _nothing_real(monkeypatch):
    monkeypatch.delenv(TOKEN, raising=False)
    monkeypatch.setattr(security_checks, "_machine_gives", lambda name, home: False)
    monkeypatch.setattr(security_checks, "read_deposit", lambda: {})
    monkeypatch.setattr(desktop_checks, "_has_screen", lambda: True)
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def test_a_machine_with_a_screen_and_no_token_gets_the_one_time_step(tmp_path):
    outcome = desktop_checks.check_browser_extension_token(_vault(tmp_path), tmp_path)

    assert outcome is not None and outcome.severity == Severity.WARN
    assert "Playwright Extension" in outcome.action and "approve" in outcome.action and "optional" in outcome.action
    assert TOKEN in outcome.action


def test_a_server_without_a_screen_left_on_the_extension_is_told_the_command(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_checks, "_has_screen", lambda: False)
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    vault = _vault(tmp_path, "    command: npx\n    args: [x, --extension]\n")

    outcome = desktop_checks.check_browser_extension_token(vault, tmp_path)

    assert outcome is not None and outcome.severity == Severity.WARN
    assert "nexgen browser mode headless" in outcome.action


@pytest.mark.parametrize("chosen", ["headless", "off"])
def test_a_machine_on_another_mode_hears_nothing_about_the_extension(tmp_path, monkeypatch, chosen):
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    browser_mode.record(chosen)

    assert desktop_checks.check_browser_extension_token(_vault(tmp_path), tmp_path) is None


def test_a_token_that_is_set_needs_no_reminder_and_its_value_is_never_printed(tmp_path, monkeypatch):
    monkeypatch.setenv(TOKEN, "do-not-print-me")

    assert desktop_checks.check_browser_extension_token(_vault(tmp_path), tmp_path) is None


def test_a_token_in_the_secrets_deposit_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(security_checks, "read_deposit", lambda: {TOKEN: "x"})

    assert desktop_checks.check_browser_extension_token(_vault(tmp_path), tmp_path) is None


def test_a_switched_off_or_missing_server_is_not_reminded_about(tmp_path):
    off = _vault(tmp_path / "a", "    enabled: false\n    command: npx\n")

    assert desktop_checks.check_browser_extension_token(off, tmp_path) is None
    assert desktop_checks.check_browser_extension_token(_vault(tmp_path / "b", None), tmp_path) is None
    assert desktop_checks.check_browser_extension_token(tmp_path / "no-vault", tmp_path) is None


def test_the_real_manifest_runs_the_check_on_a_machine_with_a_screen(tmp_path):
    """The shipped manifest has the server on: the reminder reaches the people it is meant for."""
    engine = Path(__file__).resolve().parents[3]

    outcome = desktop_checks.check_browser_extension_token(engine, tmp_path)

    assert outcome is not None and outcome.id == "desktop.browser_extension"
