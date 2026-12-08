"""`nexgen vault push` with no file sends the pending infrastructure, and never claims what it did not send."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from nexgen_core import i18n
from nexgen_core.cli import main

REGISTRY = "03-INFRA/agent-universal-layer/mcp/spaces.yaml"
MANIFEST = "03-INFRA/agent-universal-layer/mcp/manifest.yaml"


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


@pytest.fixture
def vault(tmp_path, monkeypatch) -> Path:
    """A Vault with a manifest and a note, and a bare repository as its remote."""
    repo, remote = tmp_path / "vault", tmp_path / "remote.git"
    repo.mkdir()
    _git(repo, "init", "-q", "--initial-branch=main")
    for key, value in (("user.name", "t"), ("user.email", "t"), ("commit.gpgsign", "false"),
                       ("core.hooksPath", str(tmp_path / "no-hooks"))):
        _git(repo, "config", key, value)
    (repo / MANIFEST).parent.mkdir(parents=True)
    (repo / MANIFEST).write_text("servers: {}\n", encoding="utf-8")
    (repo / "note.md").write_text("one\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    _git(repo, "init", "-q", "--bare", "--initial-branch=main", str(remote))
    _git(repo, "remote", "add", "origin", str(remote))
    _git(repo, "push", "-q", "origin", "main")
    for name in ("HOME", "USERPROFILE", "NEXGEN_HOME"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    monkeypatch.setenv("AGENT_VAULT_DATA", str(repo))
    monkeypatch.setenv("KNOWLEDGE_VAULT_PATH", str(repo))
    monkeypatch.setenv("NEXGEN_DISABLE_HOST_MUTATIONS", "1")
    monkeypatch.delenv("KNOWLEDGE_VAULT_BRANCH", raising=False)
    i18n.set_language("en")
    return repo


def _push(capsys, *argv: str) -> tuple[int, dict]:
    code = main(["vault", "push", *argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def _remote_files(vault: Path) -> list[str]:
    _git(vault, "fetch", "-q", "origin")
    return _git(vault, "ls-tree", "-r", "--name-only", "origin/main").splitlines()


def test_a_new_registry_and_a_changed_manifest_reach_the_remote(vault, capsys):
    (vault / REGISTRY).write_text("spaces: {}\n", encoding="utf-8")
    (vault / MANIFEST).write_text("servers: {}\n# changed\n", encoding="utf-8")

    code, answer = _push(capsys)

    assert code == 0 and answer["changed"] and sorted(answer["published"]) == [MANIFEST, REGISTRY]
    assert REGISTRY in _remote_files(vault)
    assert _git(vault, "show", f"origin/main:{MANIFEST}") == "servers: {}\n# changed\n"


def test_what_stays_behind_is_an_error_that_names_it(vault, capsys):
    (vault / REGISTRY).write_text("spaces: {}\n", encoding="utf-8")
    (vault / "note.md").write_text("two\n", encoding="utf-8")

    code, answer = _push(capsys)

    assert code != 0 and answer["ok"] is False and "note.md" in answer["error"]
    assert answer["published"] == [REGISTRY] and REGISTRY in _remote_files(vault)
    assert _git(vault, "show", "origin/main:note.md") == "one\n"


def test_nothing_to_publish_says_only_that(vault, capsys):
    code, answer = _push(capsys)

    assert code == 0 and answer["message"] == "Nothing to publish"
    assert answer["published"] == [] and answer["changed"] is False


def test_a_dry_run_separates_what_goes_from_what_stays(vault, capsys):
    (vault / REGISTRY).write_text("spaces: {}\n", encoding="utf-8")
    (vault / "note.md").write_text("two\n", encoding="utf-8")

    code, answer = _push(capsys, "--dry-run")

    assert code == 0 and answer["would_publish"] == [REGISTRY] and answer["would_stay"] == ["note.md"]
    assert REGISTRY not in _remote_files(vault)
