"""After `nexgen secret set | remove` the encrypted store is published, and no value goes anywhere else.

The Vault is a real git repository with a bare remote under the test's directory; the store, the key folder
and the runtime file are the isolated ones of the store's own tests.
"""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from nexgen_core import deposit_env
from nexgen_core.cli import main
from nexgen_core.processes import no_window_kwargs
from nexgen_core.secrets_store import operations
from test_nexgen_secrets_store import VALUE, _layout, isolated  # noqa: F401 - the isolating fixture


def git(repo, *args) -> str:
    return subprocess.run(["git", *args], cwd=repo, text=True, encoding="utf-8", errors="replace", capture_output=True, check=True,
                          **no_window_kwargs()).stdout


@pytest.fixture
def vault(isolated, monkeypatch):  # noqa: F811 - pytest passes the fixture by name
    monkeypatch.setenv("AGENT_SYNC_LOCK_FILE", str(isolated / "lock"))
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("getpass.getpass", lambda prompt="": VALUE)
    root, remote = isolated / "vault", isolated / "remote.git"
    git(isolated, "init", "-q", "--bare", "--initial-branch=main", str(remote))
    git(isolated, "clone", "-q", str(remote), str(root))
    for key, value in (("user.name", "Test"), ("user.email", "test@example.com"), ("commit.gpgsign", "false"),
                       ("core.hooksPath", str(isolated / "no-hooks")), ("core.autocrlf", "false")):
        git(root, "config", key, value)
    git(root, "checkout", "-q", "-B", "main")
    (root / "note.md").write_text("note\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "baseline")
    git(root, "push", "-q", "-u", "origin", "main")
    return root, remote


def test_set_and_remove_leave_the_store_published(vault, capsys):
    root, remote = vault

    assert main(["secret", "set", "FAKE_API_KEY", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["published"] is True
    assert git(root, "status", "--porcelain") == ""
    assert "99-SECRETS/secrets.yaml.age" in git(remote, "ls-tree", "-r", "--name-only", "main")

    assert main(["secret", "remove", "FAKE_API_KEY", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["published"] is True
    assert git(root, "status", "--porcelain") == ""
    assert git(remote, "rev-list", "--count", "main").strip() == "3"
    history = git(remote, "log", "-p", "main")
    assert VALUE not in history and "FAKE_API_KEY" not in git(remote, "log", "--format=%B", "main")


def test_a_publication_that_fails_says_the_remedy_and_keeps_the_key(vault, capsys):
    root, _remote = vault
    git(root, "remote", "set-url", "origin", str(root.parent / "gone.git"))

    assert main(["secret", "set", "FAKE_API_KEY"]) == 0

    out = capsys.readouterr().out
    assert "nexgen vault push" in out and VALUE not in out
    assert deposit_env.read_deposit()["FAKE_API_KEY"] == VALUE


def test_the_recipient_file_is_left_alone_when_only_its_line_endings_differ(vault):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    recipient = _layout().recipients_dir / "test-host.pub"
    crlf = recipient.read_bytes().strip() + b"\r\n"
    recipient.write_bytes(crlf)

    operations.set_value(_layout(), "FAKE_OTHER_KEY", "invented-value-2")

    assert recipient.read_bytes() == crlf


def test_a_recipient_file_that_holds_another_key_is_rewritten_with_the_same_line_endings(vault):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    recipient = _layout().recipients_dir / "test-host.pub"
    mine = recipient.read_bytes().strip()
    recipient.write_bytes(b"age1stale\r\n")

    from nexgen_core.secrets_store import store
    store.enroll(_layout())

    assert recipient.read_bytes() == mine + b"\r\n"
