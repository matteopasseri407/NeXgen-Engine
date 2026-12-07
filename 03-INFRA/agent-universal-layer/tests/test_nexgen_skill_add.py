"""`nexgen skill add` and `nexgen skill remove`: a skill comes and goes without anyone editing YAML.

A local Vault skill is declared as it is; a third-party one is pinned to the version of today and judged by the
guardian first, with the same rules and the same words as `skills update --approve`. Nothing of the skill runs.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n, skill_add, thirdparty_guard  # noqa: E402
from nexgen_core.cli import build_parser  # noqa: E402
from nexgen_core.config import load_skills_manifest  # noqa: E402
from nexgen_core.manifest_text import insert_entry  # noqa: E402


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _git(cwd: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@localhost",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@localhost"}
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout.strip()


def _upstream(tmp_path: Path, files: dict[str, str], *, mode: str | None = None) -> tuple[Path, str]:
    repo = tmp_path / "upstream"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    for name, text in files.items():
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    if mode:
        _git(repo, "update-index", "--chmod=+x", mode)
    _git(repo, "commit", "-m", "one")
    return repo, _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def remote(tmp_path, monkeypatch):
    """`o/r` is a local repository: no network, the head is whatever the test committed."""
    def serve(files: dict[str, str], *, mode: str | None = None) -> str:
        repo, head = _upstream(tmp_path, files, mode=mode)
        monkeypatch.setattr(skill_add, "remote_head", lambda repo_name: head)
        monkeypatch.setattr(thirdparty_guard, "_resolve_clone_target", lambda repo_name: str(repo))
        return head
    return serve


def _manifest(sandbox) -> Path:
    return sandbox.skills_dir / "skills.manifest.yaml"


def _entries(sandbox) -> dict:
    return load_skills_manifest(_manifest(sandbox))["skills"]


def _add(sandbox, name, source, **kw):
    return skill_add.add_skill(name, source, home=sandbox.home, vault_data=sandbox.vault, **kw)


def test_insert_entry_keeps_every_comment_and_handles_an_empty_map():
    text = "# top\nschema_version: 1\nskills:  # the skills\n  a:\n    origin: vault\n\n# tail\nother: 1\n"
    new = insert_entry(text, "skills", ["  b:", "    origin: vault"])
    assert new == ("# top\nschema_version: 1\nskills:  # the skills\n  a:\n    origin: vault\n"
                   "  b:\n    origin: vault\n\n# tail\nother: 1\n")
    assert insert_entry("skills: {}\n", "skills", ["  b:", "    origin: vault"]) == "skills:\n  b:\n    origin: vault\n"
    assert insert_entry("schema_version: 1\n", "skills", ["  b:"]) == "schema_version: 1\nskills:\n  b:\n"


def test_a_local_skill_is_declared_as_it_is(sandbox):
    folder = sandbox.skills_dir / "my-notes"
    folder.mkdir()
    (folder / "SKILL.md").write_text("---\nname: my-notes\ndescription: x\n---\n# hi\n", encoding="utf-8")
    before_text = _manifest(sandbox).read_text(encoding="utf-8")

    code, message, payload = _add(sandbox, "my-notes", "vault", clis=["claude"])

    assert code == 0, message
    assert payload["name"] == "my-notes"
    assert (payload["before"], payload["after"], payload["changed"], payload["dry_run"]) == (False, True, True, False)
    assert payload["needs_sync"] is True and payload["origin"] == "vault" and payload["waiting"] is False
    assert _entries(sandbox)["my-notes"] == {"origin": "vault", "targets": ["claude"]}
    assert _manifest(sandbox).read_text(encoding="utf-8").startswith(before_text.rstrip("\n"))
    assert list(sandbox.skills_dir.glob("skills.manifest.yaml.pre-skill-target-*.bak"))


def test_a_dry_run_shows_the_entry_and_writes_nothing(sandbox):
    (sandbox.skills_dir / "my-notes").mkdir()
    (sandbox.skills_dir / "my-notes" / "SKILL.md").write_text("# hi\n", encoding="utf-8")
    before = sandbox.tree_snapshot()

    code, message, payload = _add(sandbox, "my-notes", "vault", dry_run=True)

    assert code == 0 and payload["dry_run"] is True and payload["changed"] is True
    assert "origin: vault" in payload["entry"] and "my-notes" in message
    assert sandbox.tree_snapshot() == before


@pytest.mark.parametrize("name, source, clis, expect", [
    ("fake-skill-a", "vault", None, "already in the skills manifest"),
    ("no-folder", "vault", None, "SKILL.md"),
    ("../evil", "vault", None, "folder"),
    ("orca-cli", "vault", None, "Orca"),
    ("x", "ftp://elsewhere/x", None, "GitHub"),
    ("x", "vault", ["not-a-cli"], "not-a-cli"),
])
def test_a_request_that_cannot_work_is_refused_and_nothing_is_written(sandbox, name, source, clis, expect):
    before = sandbox.tree_snapshot()
    code, message, payload = _add(sandbox, name, source, clis=clis)
    assert code == 2 and payload is None and expect in message
    assert sandbox.tree_snapshot() == before


def test_a_prose_only_third_party_skill_is_pinned_and_turned_on(sandbox, remote):
    head = remote({"SKILL.md": "# demo\n", "notes.md": "more\n"})

    code, message, payload = _add(sandbox, "demo", "github:o/r", clis=["claude", "codex"])

    assert code == 0, message
    assert payload["verdict"] == "batch" and payload["changed"] is True and payload["waiting"] is False
    assert payload["pin"] == head
    assert _entries(sandbox)["demo"] == {"origin": "github", "repo": "o/r", "commit": head, "exposure": "lazy",
                                         "targets": ["claude", "codex"]}


def test_a_third_party_skill_in_a_subfolder_keeps_the_path(sandbox, remote):
    head = remote({"skills/demo/SKILL.md": "# demo\n"})
    code, message, _ = _add(sandbox, "demo", "https://github.com/o/r", path="skills/demo")
    assert code == 0, message
    assert _entries(sandbox)["demo"]["path"] == "skills/demo" and _entries(sandbox)["demo"]["commit"] == head


def test_a_skill_that_needs_a_yes_waits_with_the_command_that_gives_it(sandbox, remote):
    remote({"SKILL.md": "# demo\n", "data.json": "{}\n"})
    before = sandbox.tree_snapshot()

    code, message, payload = _add(sandbox, "demo", "o/r")

    assert code == 0, message
    assert payload["waiting"] is True and payload["changed"] is False and payload["after"] is False
    assert payload["verdict"] == "hold" and payload["reasons"][0].startswith("non-prose files touched")
    assert payload["command"] == "nexgen skill add demo --source o/r --approve"
    assert "--approve" in message
    assert sandbox.tree_snapshot() == before

    code, message, payload = _add(sandbox, "demo", "o/r", approve=True)
    assert code == 0, message
    assert payload["changed"] is True and payload["waiting"] is False and "demo" in _entries(sandbox)


def test_a_new_script_is_never_turned_on_even_with_a_yes(sandbox, remote):
    remote({"SKILL.md": "# demo\n", "run.sh": "echo hi\n"})
    before = sandbox.tree_snapshot()
    code, message, payload = _add(sandbox, "demo", "o/r", approve=True)
    assert code == 2 and payload is None and "approval cannot lift" in message
    assert sandbox.tree_snapshot() == before


def test_an_executable_file_is_never_turned_on(sandbox, remote):
    remote({"SKILL.md": "# demo\n", "tool.md": "x\n"}, mode="tool.md")
    code, message, _ = _add(sandbox, "demo", "o/r", approve=True)
    assert code == 2 and "approval cannot lift" in message


def test_no_network_is_an_error_not_a_guess(sandbox, monkeypatch):
    monkeypatch.setattr(skill_add, "remote_head", lambda repo_name: None)
    code, message, payload = _add(sandbox, "demo", "o/r")
    assert code == 2 and payload is None and "o/r" in message


def test_a_dry_run_of_a_third_party_skill_shows_entry_and_verdict_and_writes_nothing(sandbox, remote):
    remote({"SKILL.md": "# demo\n"})
    before = sandbox.tree_snapshot()
    code, _, payload = _add(sandbox, "demo", "o/r", dry_run=True)
    assert code == 0 and payload["dry_run"] is True and payload["verdict"] == "batch"
    assert "origin: github" in payload["entry"] and sandbox.tree_snapshot() == before


def test_remove_takes_the_entry_out_and_keeps_the_rest(sandbox):
    code, message, payload = skill_add.remove_skill("fake-skill-excluded", home=sandbox.home, vault_data=sandbox.vault)
    assert code == 0, message
    assert (payload["before"], payload["after"], payload["changed"], payload["needs_sync"]) == (True, False, True, True)
    assert list(_entries(sandbox)) == ["fake-skill-a"]


def test_remove_refuses_an_engine_skill_and_points_to_target(sandbox):
    _manifest(sandbox).write_text(_manifest(sandbox).read_text(encoding="utf-8")
                                  + "\n  shipped:\n    origin: engine\n", encoding="utf-8")
    before = sandbox.tree_snapshot()
    code, message, payload = skill_add.remove_skill("shipped", home=sandbox.home, vault_data=sandbox.vault)
    assert code == 2 and payload is None and "skill target" in message
    assert sandbox.tree_snapshot() == before


def test_remove_an_unknown_name_and_a_dry_run(sandbox):
    assert skill_add.remove_skill("nope", home=sandbox.home, vault_data=sandbox.vault)[0] == 2
    before = sandbox.tree_snapshot()
    code, _, payload = skill_add.remove_skill("fake-skill-a", dry_run=True, home=sandbox.home, vault_data=sandbox.vault)
    assert code == 0 and payload["dry_run"] is True and payload["changed"] is True
    assert sandbox.tree_snapshot() == before


def test_the_commands_answer_one_json_object_and_never_ask(sandbox, remote, capsys):
    folder = sandbox.skills_dir / "my-notes"
    folder.mkdir()
    (folder / "SKILL.md").write_text("# hi\n", encoding="utf-8")
    for verb in ("skill", "skills"):
        args = build_parser().parse_args([verb, "add", "my-notes", "--source", "vault", "--no-sync", "--json"])
        assert args.func(args) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is True and payload["applied"] is False and payload["needs_sync"] is True
        assert payload["name"] == "my-notes" and payload["changed"] is True
        args = build_parser().parse_args([verb, "remove", "my-notes", "--no-sync", "--json"])
        assert args.func(args) == 0
        assert json.loads(capsys.readouterr().out)["after"] is False

    args = build_parser().parse_args(["skill", "remove", "nope", "--json"])
    assert args.func(args) == 2
    failed = json.loads(capsys.readouterr().out)
    assert failed["ok"] is False and failed["error"] and failed["remedy"]
