"""`import`, `stack down` and `vault quarantine` answer a bot with one object, and never delete by surprise."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core import renderer_cli  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import conventions, main  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.stack import runner  # noqa: E402 - sys.path shim for cloned checkout

MANIFEST = """schema_version: 1
servers:
  known:
    tier: core
    transport: stdio
    command: fake-cmd
    targets: [claude]
"""


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _bot(capsys, *argv) -> tuple[int, dict]:
    code = main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def _files(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and not p.name.endswith(".lock")}


@pytest.fixture
def live(tmp_path, monkeypatch):
    manifest = tmp_path / "vault" / "manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(MANIFEST, encoding="utf-8")
    config = tmp_path / "home" / ".claude.json"
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"mcpServers": {"extra": {"command": "fake-cmd"}}}), encoding="utf-8")
    monkeypatch.setattr(renderer_cli, "_manifest_path", lambda: manifest)
    monkeypatch.setattr(renderer_cli, "_cli_config_path", lambda cli: config)
    monkeypatch.setattr(renderer_cli, "_manifest_lock_path", lambda: tmp_path / "state" / "m.lock")
    (tmp_path / "state").mkdir()
    return {"root": tmp_path, "manifest": manifest, "config": config}


@pytest.mark.parametrize("extra", [[], ["--dry-run"]])
def test_import_previews_without_writing(live, capsys, extra):
    before = _files(live["root"])
    code, answer = _bot(capsys, "import", "--from", "claude", *extra)

    assert code == 0 and answer["ok"] and answer["dry_run"] is True and answer["changed"] is False
    assert answer["servers"] == ["extra"] and '"extra":' in answer["stubs"]
    assert _files(live["root"]) == before


def test_import_apply_writes_and_a_second_one_finds_nothing(live, capsys):
    code, answer = _bot(capsys, "import", "--from", "claude", "--apply")
    assert code == 0 and answer["changed"] is True and answer["servers"] == ["extra"] and answer["backup"]
    assert '"extra":' in live["manifest"].read_text(encoding="utf-8")

    code, again = _bot(capsys, "import", "--from", "claude", "--apply")
    assert code == 0 and again["changed"] is False and again["servers"] == []


@pytest.mark.parametrize("case", ["contradiction", "no config", "broken config"])
def test_import_failures_are_one_object(live, capsys, case):
    extra = ["--apply", "--dry-run"] if case == "contradiction" else []
    if case == "no config":
        live["config"].unlink()
    if case == "broken config":
        live["config"].write_text("{not json", encoding="utf-8")
    code, answer = _bot(capsys, "import", "--from", "claude", *extra)

    assert code != 0 and answer["ok"] is False and answer["error"] and answer["remedy"]
    assert answer["changed"] is False


def test_stack_down_previews_without_calling_docker(capsys, monkeypatch):
    monkeypatch.setattr(runner, "_compose", lambda *a: pytest.fail("touched docker"))
    monkeypatch.setattr(runner, "docker_available", lambda: pytest.fail("asked docker"))
    code, answer = _bot(capsys, "stack", "down", "vault-library", "--dry-run")

    assert code == 0 and answer["dry_run"] and answer["changed"] is False
    assert answer["services"] == ["vault-library"]


@pytest.mark.parametrize("returncode", [0, 1])
def test_stack_down_says_which_services_did_not_stop(capsys, monkeypatch, returncode):
    monkeypatch.setattr(runner, "docker_available", lambda: (True, ""))
    monkeypatch.setattr(runner, "_compose",
                        lambda *a: subprocess.CompletedProcess(a, returncode, "", "boom"))
    code, answer = _bot(capsys, "stack", "down", "vault-library")

    assert code == returncode and answer["ok"] is (returncode == 0)
    assert answer["changed"] is (returncode == 0)
    assert answer.get("not_stopped", []) == ([] if returncode == 0 else ["vault-library"])


def test_stack_down_unknown_service_is_a_failure(capsys):
    code, answer = _bot(capsys, "stack", "down", "nothing", "--dry-run")
    assert code != 0 and answer["ok"] is False and answer["remedy"]


BRANCH = "quarantine/diverged-1"


@pytest.fixture
def vault(tmp_path, monkeypatch):
    repo = tmp_path / "vault"
    repo.mkdir()

    def git(*args):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.test",
                        "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

    git("init", "-b", "main")
    git("commit", "--allow-empty", "-m", "base")
    git("checkout", "-b", BRANCH)
    git("commit", "--allow-empty", "-m", "only here")
    git("checkout", "main")
    monkeypatch.setenv("AGENT_VAULT_DATA", str(repo))
    monkeypatch.setenv("KNOWLEDGE_VAULT_PATH", str(repo))
    return repo


def _branches(repo: Path) -> str:
    return subprocess.run(["git", "-C", str(repo), "branch", "--list"], capture_output=True, text=True,
                          check=True).stdout


def test_quarantine_lists_for_a_bot(vault, capsys):
    code, answer = _bot(capsys, "vault", "quarantine")
    assert code == 0 and answer["branches"] == [BRANCH] and answer["changed"] is False


def test_quarantine_preview_names_what_would_be_lost(vault, capsys):
    code, answer = _bot(capsys, "vault", "quarantine", "--delete", BRANCH, "--dry-run")

    assert code == 0 and answer["dry_run"] and answer["changed"] is False
    assert any("only here" in line for line in answer["commits"])
    assert BRANCH in _branches(vault)


@pytest.mark.parametrize("extra", [[], ["--dry-run"], ["--yes"]])
def test_nothing_is_ever_deleted_without_the_delete_option(vault, capsys, extra):
    code, answer = _bot(capsys, "vault", "quarantine", *extra)
    assert code == 0 and answer["changed"] is False
    assert BRANCH in _branches(vault)


def test_delete_needs_an_explicit_yes(vault, capsys):
    code, answer = _bot(capsys, "vault", "quarantine", "--delete", BRANCH)
    assert code == 2 and answer["ok"] is False and "--yes" in answer["remedy"]
    assert BRANCH in _branches(vault)

    assert main(["vault", "quarantine", "--delete", BRANCH]) == 2
    assert "--yes" in capsys.readouterr().err
    assert BRANCH in _branches(vault)

    code, answer = _bot(capsys, "vault", "quarantine", "--delete", BRANCH, "--yes")
    assert code == 0 and answer["changed"] is True
    assert BRANCH not in _branches(vault)


@pytest.mark.parametrize("branch", ["main", "quarantine/nothing"])
def test_delete_refuses_what_is_not_a_quarantine_branch(vault, capsys, branch):
    code, answer = _bot(capsys, "vault", "quarantine", "--delete", branch, "--yes")

    assert code != 0 and answer["ok"] is False and answer["changed"] is False
    assert "main" in _branches(vault)


def test_these_commands_are_declared_for_the_bot():
    assert {("import",), ("stack", "down"), ("vault", "quarantine")} <= conventions.HIDDEN_WRITES
