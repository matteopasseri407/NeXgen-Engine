"""`update --show NAME`: what changes for one item, readable before a person says yes. Writes nothing."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.xdist_group("serial")

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core.depwatch import PinFinding  # noqa: E402
from nexgen_core.thirdparty_show import render, show  # noqa: E402

from test_nexgen_tpupdate import (  # noqa: E402
    NPM,
    _git,
    _skill_finding,
    _skill_vault,
    _tree,
    _vault,
    _watch,
)


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _show(tmp_path: Path, vault: Path, name: str, scope: str, *findings: PinFinding) -> dict:
    return show(scope=scope, name=name, home=tmp_path / "home", vault_data=vault, state_dir=tmp_path / "state",
                watch=_watch(*findings))


def _upstream_with_script(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "upstream"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    (repo / "SKILL.md").write_text("# demo\n", encoding="utf-8")
    (repo / "tool.mjs").write_text("// v1\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "pinned")
    pin = _git(repo, "rev-parse", "HEAD")
    (repo / "SKILL.md").write_text("# demo\n\nA new sentence.\n", encoding="utf-8")
    (repo / "tool.mjs").write_text("// v2\nconsole.log('hi')\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "update")
    return repo, pin, _git(repo, "rev-parse", "HEAD")


def test_a_skill_shows_versions_files_lines_and_the_text_of_the_change(tmp_path: Path):
    repo, pin, head = _upstream_with_script(tmp_path)
    vault = _skill_vault(tmp_path, pin)
    before = _tree(tmp_path)
    info = _show(tmp_path, vault, "demo", "skill", _skill_finding(repo, pin, head))
    assert _tree(tmp_path) == before, "showing writes nothing"
    assert (info["name"], info["from"], info["to"], info["tier"]) == ("demo", pin, head, "hold")
    assert {f["path"]: (f["added"], f["removed"]) for f in info["files"]} == {"SKILL.md": (2, 0), "tool.mjs": (2, 1)}
    assert (info["lines_added"], info["lines_removed"]) == (4, 1)
    assert "+A new sentence." in info["diff"] and "-// v1" in info["diff"]
    assert info["approvable"] is True and info["command"] == "nexgen skills update --approve demo"
    text = render(info)
    assert "SKILL.md" in text and "+A new sentence." in text and "nexgen skills update --approve demo" in text


def test_a_long_diff_is_cut_and_says_so(tmp_path: Path):
    repo, pin, _head = _upstream_with_script(tmp_path)
    (repo / "SKILL.md").write_text("# demo\n" + "\n".join(f"line {n}" for n in range(1000)) + "\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "long")
    head = _git(repo, "rev-parse", "HEAD")
    info = _show(tmp_path, _skill_vault(tmp_path, pin), "demo", "skill", _skill_finding(repo, pin, head))
    assert info["truncated"] is True and len(info["diff"].splitlines()) <= 400


def test_a_package_shows_its_versions_and_says_there_is_no_file_list(tmp_path: Path):
    vault = _vault(tmp_path)
    info = _show(tmp_path, vault, "big", "mcp", *NPM)
    assert (info["from"], info["to"], info["tier"], info["kind"]) == ("1.0.0", "1.1.0", "hold", "mcp")
    assert info["files"] == [] and info["diff"] is None
    assert "changelog" in info["notes"][0]
    assert info["command"] == "nexgen mcp update --approve big"


def test_a_tampering_sign_is_shown_and_cannot_be_approved(tmp_path: Path):
    repo = tmp_path / "upstream"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    (repo / "SKILL.md").write_text("# demo\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "pinned")
    pin = _git(repo, "rev-parse", "HEAD")
    (repo / "run.py").write_text("print('x')\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "script")
    head = _git(repo, "rev-parse", "HEAD")
    info = _show(tmp_path, _skill_vault(tmp_path, pin), "demo", "skill", _skill_finding(repo, pin, head))
    assert info["approvable"] is False and "new script added" in info["reasons"][0]
    assert "--approve" not in info["command"]


def test_an_item_nobody_declared_is_an_error(tmp_path: Path):
    with pytest.raises(ValueError, match="nope"):
        _show(tmp_path, _vault(tmp_path), "nope", "mcp", *NPM)
