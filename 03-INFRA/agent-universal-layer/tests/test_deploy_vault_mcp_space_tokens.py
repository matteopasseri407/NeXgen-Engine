"""The administrator's command on a server with spaces: create, list and revoke a computer's token.

Every token here is made by the command inside a temporary folder and opens nothing else.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from vault_mcp_server import admin  # noqa: E402
from vault_mcp_server.clients import fingerprint  # noqa: E402


def _space(tmp_path: Path, **extra) -> tuple[list[str], Path]:
    """A deployed space as `nexgen deploy vault-mcp` leaves it, and the arguments that name it."""
    folder = tmp_path / "spaces" / "administration"
    folder.mkdir(parents=True)
    clients = folder / "access" / "clients.json"
    (folder / "space.json").write_text(json.dumps({
        "clients_file": str(clients), "token_variable": "VAULT_ADMINISTRATION_TOKEN",
        "nodes": ["office-1", "server"], "read_only_nodes": ["office-2"], **extra,
    }), encoding="utf-8")
    return ["--space", "administration", "--spaces-dir", str(tmp_path / "spaces")], clients


def _run(capsys, monkeypatch, *argv: str, keyboard: bool = True) -> tuple[int, dict]:
    monkeypatch.setattr(sys.stdout, "isatty", lambda: keyboard, raising=False)
    code = admin.main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_a_token_is_shown_once_and_only_its_fingerprint_is_kept(tmp_path, monkeypatch, capsys):
    where, clients = _space(tmp_path)

    code, added = _run(capsys, monkeypatch, "add", *where, "--id", "office-1")

    assert code == 0 and added["ok"] and added["changed"]
    assert (added["mode"], added["variable"]) == ("read-write", "VAULT_ADMINISTRATION_TOKEN")
    stored = clients.read_text(encoding="utf-8")
    assert added["token"] not in stored and fingerprint(added["token"]) in stored
    code, listed = _run(capsys, monkeypatch, "list", *where)
    assert listed == {"ok": True, "changed": False, "computers": [{"computer": "office-1", "mode": "read-write"}]}


def test_the_registry_decides_who_may_have_a_token_and_in_which_mode(tmp_path, monkeypatch, capsys):
    where, clients = _space(tmp_path)

    code, reader = _run(capsys, monkeypatch, "add", *where, "--id", "office-2")
    assert (code, reader["mode"]) == (0, "read")
    code, asked = _run(capsys, monkeypatch, "add", *where, "--id", "server", "--read-only")
    assert (code, asked["mode"]) == (0, "read")
    code, stranger = _run(capsys, monkeypatch, "add", *where, "--id", "warehouse")

    assert code == 2 and stranger["ok"] is False and stranger["remedy"]
    assert "not listed for space 'administration'" in stranger["error"]
    assert "warehouse" not in clients.read_text(encoding="utf-8")


def test_dry_run_writes_nothing_and_shows_no_token(tmp_path, monkeypatch, capsys):
    where, clients = _space(tmp_path)

    code, preview = _run(capsys, monkeypatch, "add", *where, "--id", "office-1", "--dry-run", keyboard=False)

    assert code == 0 and preview["dry_run"] and preview["changed"] is False and "token" not in preview
    assert not clients.exists()
    _run(capsys, monkeypatch, "add", *where, "--id", "office-1")
    before = clients.read_bytes()
    code, _ = _run(capsys, monkeypatch, "revoke", *where, "--id", "office-1", "--dry-run")
    assert code == 0 and clients.read_bytes() == before
    code, revoked = _run(capsys, monkeypatch, "revoke", *where, "--id", "office-1")
    assert revoked["changed"] and json.loads(clients.read_text(encoding="utf-8")) == {"clients": []}


@pytest.mark.parametrize("argv", [["add", "--id", "office-1"], ["revoke", "--id", "office-9"]])
def test_a_refusal_changes_nothing(tmp_path, monkeypatch, capsys, argv):
    where, clients = _space(tmp_path)

    code, refused = _run(capsys, monkeypatch, argv[0], *where, *argv[1:], keyboard=False)

    assert code == 2 and refused["ok"] is False and not clients.exists()


def test_a_space_nobody_deployed_says_which_command_deploys_it(tmp_path, monkeypatch, capsys):
    code, refused = _run(capsys, monkeypatch, "list", "--space", "ghost", "--spaces-dir", str(tmp_path))

    assert code == 2 and "nexgen deploy vault-mcp --space ghost" in refused["error"]
