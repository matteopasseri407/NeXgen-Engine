"""`mcp try`, `promote`, `drop` and `check` answer a bot with one object, and a preview writes nothing."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core import mcp_check, mcp_trials  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import conventions, main  # noqa: E402 - sys.path shim for cloned checkout

MANIFEST = """schema_version: 2
servers:
  lazy-mcp:
    tier: core
    transport: stdio
    command: python3
    targets: [claude, codex]
"""


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


@pytest.fixture
def env(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    folder = vault / "03-INFRA" / "agent-universal-layer" / "mcp"
    folder.mkdir(parents=True)
    (folder / "manifest.yaml").write_text(MANIFEST, encoding="utf-8")
    for name, value in {"AGENT_VAULT_DATA": vault, "KNOWLEDGE_VAULT_PATH": vault, "AGENT_STATE_DIR": tmp_path / "state",
                        "NEXGEN_HOME": tmp_path / "home", "NEXGEN_DISABLE_HOST_MUTATIONS": "1"}.items():
        monkeypatch.setenv(name, str(value))
    return tmp_path


def _files(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and not p.name.endswith(".lock")}


def _bot(capsys, *argv) -> tuple[int, dict]:
    code = main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


TRY = ("mcp", "try", "probe", "--command", "npx")


def test_try_previews_without_writing_then_writes(env, capsys):
    before = _files(env)
    code, answer = _bot(capsys, *TRY, "--dry-run")

    assert code == 0 and answer["ok"] and answer["dry_run"] and answer["changed"] is True  # it would change
    assert answer["name"] == "probe" and answer["hours"] == 24
    assert _files(env) == before

    code, answer = _bot(capsys, *TRY)
    assert code == 0 and answer["changed"] is True and answer["dry_run"] is False
    assert "probe" in mcp_trials.active()


@pytest.mark.parametrize("extra", [["--for", "999"], ["--env", "TOKEN=sk-live-0123456789abcdef"]])
def test_try_refuses_the_same_things_in_a_preview(env, capsys, extra):
    code, answer = _bot(capsys, *TRY, *extra, "--dry-run")

    assert code != 0 and answer["ok"] is False and answer["error"] and answer["remedy"]
    assert not mcp_trials.active()


@pytest.mark.parametrize("verb", ["promote", "drop"])
def test_promote_and_drop_preview_without_writing_then_act(env, capsys, verb):
    assert main(list(TRY)) == 0
    capsys.readouterr()
    before = _files(env)

    code, answer = _bot(capsys, "mcp", verb, "probe", "--dry-run")
    assert code == 0 and answer["dry_run"] and answer["changed"] is True
    assert _files(env) == before

    code, answer = _bot(capsys, "mcp", verb, "probe")
    assert code == 0 and answer["changed"] is True
    assert "probe" not in mcp_trials.active()


@pytest.mark.parametrize("verb", ["promote", "drop"])
def test_an_unknown_trial_is_a_failure_with_a_remedy(env, capsys, verb):
    for extra in ([], ["--dry-run"]):
        code, answer = _bot(capsys, "mcp", verb, "nothing", *extra)
        assert code != 0 and answer["ok"] is False and answer["changed"] is False
        assert "nothing" in answer["error"] and "mcp trials" in answer["remedy"]


def test_check_answers_one_object_per_cli(env, capsys, monkeypatch):
    monkeypatch.setattr(mcp_check, "check_gateway",
                        lambda renderer, cli, timeout: mcp_check.CliResult(cli, served=["a"], seconds=1.0))
    code, answer = _bot(capsys, "mcp", "check", "--cli", "claude")

    assert code == 0 and answer["ok"] and answer["changed"] is False
    assert answer["results"] == [{"cli": "claude", "ok": True, "served": ["a"], "problems": [], "seconds": 1.0}]


def test_check_stops_at_its_time_limit(env, capsys, monkeypatch):
    clock = iter(range(0, 10_000, 100))
    monkeypatch.setattr("nexgen_core.cli.mcp_bot.time.monotonic", lambda: next(clock))
    asked = []
    monkeypatch.setattr(mcp_check, "check_gateway",
                        lambda renderer, cli, timeout: asked.append(timeout) or mcp_check.CliResult(cli))
    code, answer = _bot(capsys, "mcp", "check", "--max-seconds", "250")

    assert code != 0 and answer["ok"] is False and "time limit" in answer["error"]
    assert answer["not_checked"] and all(timeout <= 250 for timeout in asked)


def test_these_commands_are_declared_for_the_bot():
    assert {("mcp", "try"), ("mcp", "promote"), ("mcp", "drop")} <= conventions.HIDDEN_WRITES
    assert ("mcp", "check") in conventions.HIDDEN_READS


def test_add_preview_says_it_would_change_and_writes_nothing(env, capsys):
    before = _files(env)

    code, answer = _bot(capsys, "mcp", "add", "preview-me", "--command", "npx", "--targets", "claude", "--dry-run")

    assert code == 0 and answer["dry_run"] and answer["changed"] is True and answer["applied"] is False
    assert _files(env) == before
