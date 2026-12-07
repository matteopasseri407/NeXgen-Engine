"""`skills sync`, `index` and `adopt` answer a bot with one object, and a preview writes nothing."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import conventions, main  # noqa: E402 - sys.path shim for cloned checkout

MANIFEST = """schema_version: 1
skills:
  same-one:
    origin: vault
    exposure: core
    targets: [claude]
"""


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


@pytest.fixture
def env(tmp_path, monkeypatch):
    vault, engine, home = tmp_path / "vault", tmp_path / "engine", tmp_path / "home"
    layer = vault / "03-INFRA" / "agent-universal-layer" / "skills"
    for root in (layer, engine / "agent-universal-layer" / "skills"):
        (root / "same-one").mkdir(parents=True)
        (root / "same-one" / "SKILL.md").write_text("---\nname: same-one\ndescription: d\n---\nx\n", encoding="utf-8")
    (layer / "skills.manifest.yaml").write_text(MANIFEST, encoding="utf-8")
    home.mkdir()
    for name, value in {"AGENT_VAULT_DATA": vault, "KNOWLEDGE_VAULT_PATH": vault, "AGENT_ENGINE_ROOT": engine,
                        "AGENT_STATE_DIR": tmp_path / "state", "NEXGEN_HOME": home,
                        "NEXGEN_DISABLE_HOST_MUTATIONS": "1"}.items():
        monkeypatch.setenv(name, str(value))
    return tmp_path


def _tree(root: Path) -> list[tuple[str, bytes | None]]:
    """Every folder and file with its content, so a preview that only creates an empty folder is caught too."""
    return [(str(p.relative_to(root)), p.read_bytes() if p.is_file() else None)
            for p in sorted(root.rglob("*")) if not p.name.endswith(".lock")]


def _bot(capsys, *argv) -> tuple[int, dict]:
    code = main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("verb", ["sync", "apply", "index"])
def test_preview_writes_nothing_and_says_what_would_change(env, capsys, verb):
    before = _tree(env)
    code, answer = _bot(capsys, "skills", verb, "--dry-run")

    assert code == 0 and answer["ok"] and answer["dry_run"] and answer["changed"] is False
    assert answer["would_change"] is True and answer["actions"]
    assert _tree(env) == before


@pytest.mark.parametrize("verb", ["sync", "index"])
def test_a_second_run_changes_nothing(env, capsys, verb):
    code, first = _bot(capsys, "skills", verb)
    assert code == 0 and first["changed"] is True and first["dry_run"] is False

    code, second = _bot(capsys, "skills", verb)
    assert code == 0 and second["changed"] is False
    code, preview = _bot(capsys, "skills", verb, "--dry-run")
    assert preview["would_change"] is False


def test_sync_preview_names_a_view_that_is_no_longer_declared(env, capsys):
    assert _bot(capsys, "skills", "sync")[0] == 0
    manifest = env / "vault" / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml"
    manifest.write_text(MANIFEST.replace("targets: [claude]", "targets: []"), encoding="utf-8")
    before = _tree(env)

    code, answer = _bot(capsys, "skills", "sync", "--dry-run")
    assert code == 0 and any("remove" in line and "same-one" in line for line in answer["actions"])
    assert _tree(env) == before


@pytest.mark.parametrize("verb", ["sync", "index", "adopt"])
def test_a_broken_manifest_is_one_failure_object(env, capsys, verb):
    manifest = env / "vault" / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml"
    manifest.write_text("skills: [unclosed", encoding="utf-8")

    code, answer = _bot(capsys, "skills", verb)
    assert code != 0 and answer["ok"] is False and answer["error"] and answer["remedy"]


def test_adopt_lists_then_previews_then_adopts(env, capsys):
    before = _tree(env)
    code, listed = _bot(capsys, "skills", "adopt")
    assert code == 0 and listed["changed"] is False
    assert listed["candidates"] == [{"name": "same-one", "status": "same", "difference": ""}]

    code, preview = _bot(capsys, "skills", "adopt", "--all", "--dry-run")
    assert code == 0 and preview["dry_run"] and preview["changed"] is False
    assert preview["outcomes"][0]["name"] == "same-one"
    assert _tree(env) == before

    code, done = _bot(capsys, "skills", "adopt", "--all")
    assert code == 0 and done["changed"] is True and done["outcomes"][0]["adopted"] is True


@pytest.mark.parametrize("argv", [["nothing-shipped"], ["same-one", "--all"]])
def test_adopt_refusals_are_failures_with_a_remedy(env, capsys, argv):
    code, answer = _bot(capsys, "skills", "adopt", *argv)

    assert code != 0 and answer["ok"] is False and answer["changed"] is False and answer["remedy"]


def test_these_commands_are_declared_for_the_bot():
    assert {("skills", "sync"), ("skills", "index"), ("skills", "adopt")} <= conventions.HIDDEN_WRITES
