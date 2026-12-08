"""`nexgen secret status`: which keys the manifest needs and the machine lacks, by name, never a value.

A bot reads this to tell a person what is missing; the value is typed at the keyboard of the machine with the
command the engine already has. The one rule that must never bend: no value, no part of a value, and no
length of one, appears anywhere in the output.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import main  # noqa: E402 - sys.path shim for cloned checkout

SECRET_VALUE = "sk-live-0123456789abcdefSECRETVALUE"


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    i18n.set_language("en")
    monkeypatch.delenv("FAKE_TOKEN", raising=False)
    yield
    i18n.set_language(None)


def _deposit(sandbox, monkeypatch, text: str) -> None:
    path = sandbox.home / "secrets.env"
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)
    monkeypatch.setenv("NEXGEN_SECRETS_ENV", str(path))


def _status(capsys, *extra: str) -> tuple[int, dict]:
    code = main(["secret", "status", "--json", *extra])
    return code, json.loads(capsys.readouterr().out)


def test_a_key_the_manifest_needs_and_the_deposit_lacks_is_listed_with_who_uses_it(sandbox, monkeypatch, capsys):
    _deposit(sandbox, monkeypatch, "")
    code, reply = _status(capsys)
    assert code == 0
    assert reply["ok"] is True
    missing = {item["name"]: item["used_by"] for item in reply["missing"]}
    assert missing["FAKE_TOKEN"] == ["fake-http-api"]


def test_a_key_in_the_deposit_is_not_missing(sandbox, monkeypatch, capsys):
    _deposit(sandbox, monkeypatch, f"export FAKE_TOKEN='{SECRET_VALUE}'\n")
    _code, reply = _status(capsys)
    assert "FAKE_TOKEN" not in {item["name"] for item in reply["missing"]}


def test_no_value_and_no_length_ever_appears(sandbox, monkeypatch, capsys):
    _deposit(sandbox, monkeypatch, f"export FAKE_TOKEN='{SECRET_VALUE}'\nexport OTHER_KEY='{SECRET_VALUE}'\n")
    main(["secret", "status", "--json"])
    as_json = capsys.readouterr().out
    main(["secret", "status"])
    as_text = capsys.readouterr().out
    for text in (as_json, as_text):
        assert SECRET_VALUE not in text
        assert SECRET_VALUE[:6] not in text
        assert str(len(SECRET_VALUE)) not in text


def test_the_plain_text_names_the_key_and_the_command_that_adds_it(sandbox, monkeypatch, capsys):
    _deposit(sandbox, monkeypatch, "")
    assert main(["secret", "status"]) == 0
    out = capsys.readouterr().out
    assert "FAKE_TOKEN" in out and "fake-http-api" in out
    assert "nexgen secret set FAKE_TOKEN" in out


def test_nothing_missing_says_so_in_one_line(sandbox, monkeypatch, capsys):
    _deposit(sandbox, monkeypatch, "export FAKE_TOKEN='x'\n")
    assert main(["secret", "status"]) == 0
    assert "No key is missing" in capsys.readouterr().out


def test_an_unreadable_manifest_is_an_error_with_a_remedy(sandbox, monkeypatch, capsys):
    (sandbox.mcp_dir / "manifest.yaml").write_text("servers: [this is: not valid", encoding="utf-8")
    code = main(["secret", "status", "--json"])
    reply = json.loads(capsys.readouterr().out)
    assert code != 0
    assert reply["ok"] is False and reply["error"] and reply["remedy"]


def test_a_configuration_variable_is_not_offered_as_a_secret(sandbox, monkeypatch, capsys):
    manifest = sandbox.mcp_dir / "manifest.yaml"
    manifest.write_text(json.dumps({"schema_version": 1, "servers": {"demo": {
        "command": "demo", "args": ["${DEMO_VENV}", "${N8N_TUNNEL_PORT}", "${DEPS_WORKSPACE}", "${DEMO_TOKEN}"],
        "targets": ["claude"]}}}), encoding="utf-8")
    _deposit(sandbox, monkeypatch, "")
    for name in ("DEMO_VENV", "N8N_TUNNEL_PORT", "DEPS_WORKSPACE", "DEMO_TOKEN"):
        monkeypatch.delenv(name, raising=False)

    _code, reply = _status(capsys)
    assert {item["name"]: (item["kind"], item["command"]) for item in reply["missing"]} == {
        "DEMO_TOKEN": ("secret", "nexgen secret set DEMO_TOKEN"),
        "DEMO_VENV": ("config", None),
        "N8N_TUNNEL_PORT": ("config", "nexgen stack up n8n"),
    }
    assert main(["secret", "status"]) == 0
    out = capsys.readouterr().out
    assert "configuration variable(s) missing (not secrets)" in out
    assert "nexgen secret set DEMO_VENV" not in out and "no command that sets it" in out
