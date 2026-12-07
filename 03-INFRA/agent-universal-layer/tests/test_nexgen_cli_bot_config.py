"""`config` is the one setting a bot may need to change; the other leftovers are not for a bot, and say why."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import conventions, main  # noqa: E402 - sys.path shim for cloned checkout


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


@pytest.fixture
def remotes(tmp_path, monkeypatch):
    path = tmp_path / "vault" / "03-INFRA" / "agent-universal-layer" / "sync" / "remotes.yaml"
    path.parent.mkdir(parents=True)
    path.write_text("schema_version: 1\nauthoritative_remote: origin\nmirrors: [backup]\n", encoding="utf-8")
    for name in ("AGENT_VAULT_DATA", "KNOWLEDGE_VAULT_PATH"):
        monkeypatch.setenv(name, str(tmp_path / "vault"))
    for name in ("KNOWLEDGE_VAULT_REMOTE", "KNOWLEDGE_VAULT_MIRRORS"):
        monkeypatch.delenv(name, raising=False)
    return path


def _bot(capsys, *argv) -> tuple[int, dict]:
    code = main(["config", *argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("field, value", [("authoritative_remote", "origin"), ("mirrors", ["backup"])])
def test_reading_is_one_object(remotes, capsys, field, value):
    code, answer = _bot(capsys, field)
    assert code == 0 and answer["ok"] and answer["changed"] is False and answer["value"] == value


def test_a_preview_writes_nothing(remotes, capsys):
    before = remotes.read_bytes()
    code, answer = _bot(capsys, "authoritative_remote", "other", "--dry-run")

    assert code == 0 and answer["dry_run"] and answer["changed"] is False and answer["would_change"] is True
    assert answer["value"] == "other" and answer["previous"] == "origin"
    assert remotes.read_bytes() == before


def test_a_change_is_written_once(remotes, capsys):
    code, answer = _bot(capsys, "authoritative_remote", "other")
    assert code == 0 and answer["changed"] is True and "vault push" in answer["next"]
    assert yaml.safe_load(remotes.read_text(encoding="utf-8"))["authoritative_remote"] == "other"

    before = remotes.read_bytes()
    code, again = _bot(capsys, "authoritative_remote", "other")
    assert code == 0 and again["changed"] is False
    assert remotes.read_bytes() == before


@pytest.mark.parametrize("argv", [["mirrors", "x"], ["authoritative_remote", "  "]])
def test_what_cannot_be_set_is_a_failure_with_a_remedy(remotes, capsys, argv):
    before = remotes.read_bytes()
    code, answer = _bot(capsys, *argv)

    assert code != 0 and answer["ok"] is False and answer["error"] and answer["remedy"]
    assert remotes.read_bytes() == before


def test_a_broken_file_is_a_failure_and_stays_as_it_is(remotes, capsys):
    remotes.write_text("mirrors: [unclosed", encoding="utf-8")
    code, answer = _bot(capsys, "authoritative_remote", "other")

    assert code != 0 and answer["ok"] is False
    assert remotes.read_text(encoding="utf-8") == "mirrors: [unclosed"


def test_no_command_is_left_waiting_for_a_machine_answer():
    assert not hasattr(conventions, "TODO_WRITES")
    assert ("config",) in conventions.HIDDEN_WRITES
    left_out = {("heartbeat",), ("notify-failure",), ("bootstrap-alerts",), ("notify",),
                ("tool", "update-notifier"), ("maintainer", "register"), ("tool", "chrome")}
    assert left_out <= set(conventions.EXCEPTIONS)
    assert "retired" in conventions.EXCEPTIONS[("tool", "chrome")].lower()
