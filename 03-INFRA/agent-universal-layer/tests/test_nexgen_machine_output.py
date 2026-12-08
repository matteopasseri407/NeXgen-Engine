"""`--json` on `sync`, `vault push` and `vault groom`: one object saying what changed, and the same shape on failure.

A bot in a chat reads this instead of parsing sentences. Success is `{"ok": true, "changed": ...}`; a failure is
`{"ok": false, "error": ..., "remedy": ...}` with a non-zero exit code, and nothing else on stdout.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import main  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.guard_result import GuardMode, GuardResult  # noqa: E402 - sys.path shim for cloned checkout


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _an_existing_vault(tmp_path: Path, monkeypatch) -> None:
    """`sync` refuses a machine with no Vault folder; CI's home is empty, so the test brings one."""
    monkeypatch.setenv("KNOWLEDGE_VAULT_PATH", str(tmp_path))
    monkeypatch.delenv("AGENT_VAULT_DATA", raising=False)


def _fake_run(result: GuardResult):
    return lambda self, **kwargs: result


def test_sync_json_says_what_the_alignment_did(tmp_path, monkeypatch, capsys):
    _an_existing_vault(tmp_path, monkeypatch)
    result = GuardResult(success=True, mode=GuardMode.APPLY, message="Aligned", exit_code=0,
                         actions_taken=["MCP configurations regenerated for every CLI"])
    monkeypatch.setattr("nexgen_core.guard.GuardRunner.run", _fake_run(result))
    monkeypatch.setattr("nexgen_core.deposit_env.load_deposit_into_environment", lambda: None)

    code = main(["sync", "--json"])
    reply = json.loads(capsys.readouterr().out)

    assert code == 0
    assert reply == {"ok": True, "changed": True, "actions": ["MCP configurations regenerated for every CLI"],
                     "message": "Aligned"}


def test_sync_json_failure_has_error_and_remedy_and_a_non_zero_code(tmp_path, monkeypatch, capsys):
    _an_existing_vault(tmp_path, monkeypatch)
    result = GuardResult(success=False, mode=GuardMode.APPLY, message="Another sync is running", exit_code=75)
    monkeypatch.setattr("nexgen_core.guard.GuardRunner.run", _fake_run(result))
    monkeypatch.setattr("nexgen_core.deposit_env.load_deposit_into_environment", lambda: None)

    code = main(["sync", "--json"])
    reply = json.loads(capsys.readouterr().out)

    assert code == 75
    assert reply["ok"] is False and reply["error"] == "Another sync is running"
    assert "nexgen doctor" in reply["remedy"]


def _vault(tmp_path: Path, monkeypatch) -> Path:
    vault = tmp_path / "vault"
    vault.mkdir()
    for args in (["init", "-q"], ["config", "user.email", "t@example.invalid"], ["config", "user.name", "t"]):
        subprocess.run(["git", "-C", str(vault), *args], check=True)
    (vault / "note.md").write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(vault), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(vault), "commit", "-qm", "init"], check=True)
    monkeypatch.setenv("KNOWLEDGE_VAULT_PATH", str(vault))
    monkeypatch.setenv("NEXGEN_DISABLE_HOST_MUTATIONS", "1")
    return vault


def test_vault_push_dry_run_lists_what_would_go_and_publishes_nothing(tmp_path, monkeypatch, capsys):
    vault = _vault(tmp_path, monkeypatch)
    (vault / "note.md").write_text("two\n", encoding="utf-8")
    head = subprocess.run(["git", "-C", str(vault), "rev-parse", "HEAD"], capture_output=True, text=True).stdout

    code = main(["vault", "push", "--dry-run", "--json"])
    reply = json.loads(capsys.readouterr().out)

    assert code == 0
    assert reply == {"ok": True, "changed": False, "dry_run": True, "would_publish": ["note.md"]}
    assert subprocess.run(["git", "-C", str(vault), "rev-parse", "HEAD"], capture_output=True, text=True).stdout == head


def test_vault_push_dry_run_in_words_when_there_is_nothing(tmp_path, monkeypatch, capsys):
    _vault(tmp_path, monkeypatch)
    assert main(["vault", "push", "--dry-run"]) == 0
    assert "Nothing to publish" in capsys.readouterr().out


def test_vault_push_json_failure_names_the_remedy(tmp_path, monkeypatch, capsys):
    _vault(tmp_path, monkeypatch)
    monkeypatch.setattr("nexgen_core.publisher.Publisher.publish", lambda self, **kw: (1, "Refusing to publish"))

    code = main(["vault", "push", "--json"])
    reply = json.loads(capsys.readouterr().out)

    assert code == 1
    assert reply["ok"] is False and reply["error"] == "Refusing to publish" and "nexgen doctor" in reply["remedy"]


def test_vault_groom_json_reports_the_mode_and_whether_the_vault_moved(tmp_path, monkeypatch, capsys):
    _vault(tmp_path, monkeypatch)
    monkeypatch.setattr("nexgen_core.tools.vault_groom.main", lambda argv: print("preview ok") or 0)

    code = main(["vault", "groom", "--json"])
    reply = json.loads(capsys.readouterr().out)

    assert code == 0
    assert reply["ok"] is True and reply["mode"] == "preview" and reply["changed"] is False
    assert reply["output"] == ["preview ok"]


def test_vault_groom_accepts_yes_and_dry_run_forces_the_preview(tmp_path, monkeypatch, capsys):
    _vault(tmp_path, monkeypatch)
    seen = []
    monkeypatch.setattr("nexgen_core.tools.vault_groom.main", lambda argv: seen.append(list(argv)) or 0)

    assert main(["vault", "groom", "apply", "--yes"]) == 0
    assert main(["vault", "groom", "apply", "--dry-run"]) == 0
    assert seen == [["apply", "--yes"], []]
    capsys.readouterr()


@pytest.mark.parametrize("flags, expected_code, expected_answer", [(["--yes"], 0, "yes"), ([], 2, None)])
def test_vault_groom_apply_takes_yes_as_the_confirmation_and_refuses_without_a_keyboard(
        tmp_path, monkeypatch, capsys, flags, expected_code, expected_answer):
    from nexgen_core.vault import groom

    _vault(tmp_path, monkeypatch)
    answers = []
    monkeypatch.setattr("nexgen_core.keyboard.present", lambda: False)
    monkeypatch.setattr(groom, "get_runner", lambda *a: object())  # no model is ever started
    monkeypatch.setattr(groom, "apply", lambda **kw: answers.append(kw["input_func"]("Proceed? > ")) or 0)

    code = main(["vault", "groom", "apply", *flags, "--json"])
    reply = json.loads(capsys.readouterr().out)

    assert code == expected_code
    assert answers == ([expected_answer] if expected_answer else [])
    if expected_answer is None:
        assert reply["ok"] is False and "apply --yes" in reply["error"] and "apply --yes" in reply["remedy"]


def test_mcp_add_json_failure_has_error_and_remedy(sandbox, capsys):
    code = main(["mcp", "add", "fake-stdio-tool", "--command", "x", "--json"])
    reply = json.loads(capsys.readouterr().out)
    assert code != 0
    assert reply["ok"] is False and reply["error"] and reply["remedy"]
