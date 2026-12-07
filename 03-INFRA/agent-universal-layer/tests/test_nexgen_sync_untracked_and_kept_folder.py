"""A file the person never committed is reported, not counted as a change; `skill remove` says the folder stays."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from conftest import REAL_VAULT  # noqa: F401 - puts the engine on the path

from nexgen_core import guard_git, i18n, skill_add
from nexgen_core.action_notes import is_warning


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _vault_with_a_skill(tmp_path: Path) -> Path:
    vault = tmp_path / "vault"
    skills = vault / "03-INFRA" / "agent-universal-layer" / "skills"
    (skills / "mine").mkdir(parents=True)
    (skills / "mine" / "SKILL.md").write_text("---\nname: mine\ndescription: d\n---\nx\n", encoding="utf-8")
    (skills / "skills.manifest.yaml").write_text("version: 1\nskills:\n  mine:\n    origin: vault\n", encoding="utf-8")
    return vault


def test_the_untracked_file_notice_is_a_warning(tmp_path: Path) -> None:
    vault = _vault_with_a_skill(tmp_path)
    subprocess.run(["git", "init", "-q", str(vault)], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    actions: list[str] = []

    guard_git._auto_commit_and_report(vault, actions)

    notices = [a for a in actions if "never committed" in a]
    assert notices, actions
    assert all(is_warning(a) for a in notices), "`sync --json` counts every note that is not a warning as a change"


@pytest.mark.parametrize("dry_run", [True, False])
def test_removing_a_vault_skill_says_the_folder_stays(tmp_path: Path, dry_run: bool) -> None:
    vault = _vault_with_a_skill(tmp_path)

    code, message, payload = skill_add.remove_skill("mine", dry_run=dry_run, home=tmp_path / "home", vault_data=vault)

    folder = vault / "03-INFRA" / "agent-universal-layer" / "skills" / "mine"
    assert code == 0, message
    assert folder.is_dir()
    assert Path(payload["kept_folder"]) == folder
    assert "delete it yourself if you do not need it" in payload["note"]
    assert payload["note"] in message
