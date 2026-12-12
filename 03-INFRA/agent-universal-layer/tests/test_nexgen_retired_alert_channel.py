"""A machine left with no way to alert anyone says so, and names what to set.

Only the presence of a name is ever read: the old values must not reach the report.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n, notify  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks import retired_leftover_checks, security_checks  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import Severity  # noqa: E402 - sys.path shim for cloned checkout

SECRET = "123456:not-a-real-token"


@pytest.fixture(autouse=True)
def _a_machine_with_nothing(monkeypatch, tmp_path):
    """No variables from this machine: not its environment, its registry or its secrets deposit."""
    for name in ("AGENT_ALERT_WEBHOOK_URL", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NEXGEN_SECRETS_ENV", str(tmp_path / "secrets.env"))
    monkeypatch.setattr(security_checks, "_machine_gives", lambda _name, _home: False)
    monkeypatch.setattr(notify, "desktop_is_available", lambda: True)
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _check(home: Path):
    return retired_leftover_checks.check_alert_channel(home)


def test_no_webhook_and_no_desktop_is_a_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "desktop_is_available", lambda: False)

    outcome = _check(tmp_path)

    assert outcome.severity == Severity.WARN
    assert "AGENT_ALERT_WEBHOOK_URL" in outcome.action


def test_an_old_telegram_name_is_not_a_diagnostic(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", SECRET)

    outcome = _check(tmp_path)

    assert outcome.severity == Severity.OK
    assert "TELEGRAM" not in f"{outcome.message} {outcome.action} {outcome.detail}"
    assert outcome.shown is False
    assert SECRET not in f"{outcome.message} {outcome.action} {outcome.detail}"


def test_an_old_telegram_name_in_the_secrets_deposit_is_ignored(tmp_path):
    deposit = tmp_path / "secrets.env"
    deposit.write_text(f"export TELEGRAM_CHAT_ID={SECRET}\n", encoding="utf-8")
    deposit.chmod(0o600)

    outcome = _check(tmp_path)

    assert outcome.severity == Severity.OK
    assert outcome.shown is False
    assert SECRET not in f"{outcome.message} {outcome.action} {outcome.detail}"


def test_a_webhook_is_a_working_alert_channel(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", SECRET)
    monkeypatch.setenv("AGENT_ALERT_WEBHOOK_URL", "https://example.invalid/hook")

    assert _check(tmp_path).severity == Severity.OK


def test_a_desktop_alone_is_a_working_channel(tmp_path):
    assert _check(tmp_path).severity == Severity.OK
