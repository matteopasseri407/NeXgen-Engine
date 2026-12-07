"""`nexgen skill target`: one skill on or off for one CLI, in the skills manifest.

Same switch as `mcp target`, on the other manifest. A skill that declares no
`targets` applies to every CLI, so switching it off for one writes the explicit
list of the others; every other key of the entry keeps its bytes.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.cli import build_parser  # noqa: E402
from nexgen_core.config import load_skills_manifest  # noqa: E402
from nexgen_core.skill_targets import set_skill_target  # noqa: E402
from nexgen_core.skills import SkillMaterializer  # noqa: E402


def _manifest(sandbox) -> Path:
    return sandbox.skills_dir / "skills.manifest.yaml"


def _entry(sandbox, name: str) -> dict:
    return load_skills_manifest(_manifest(sandbox))["skills"][name]


def _backups(sandbox) -> list[Path]:
    return sorted(sandbox.skills_dir.glob("skills.manifest.yaml.pre-skill-target-*.bak"))


def test_target_off_removes_only_that_cli(sandbox):
    before = _entry(sandbox, "fake-skill-a")
    assert before["targets"] == ["claude", "codex"]

    code, message, payload = set_skill_target(
        "fake-skill-a", "codex", False, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    after = _entry(sandbox, "fake-skill-a")
    assert after["targets"] == ["claude"]
    assert after["origin"] == "vault", "the rest of the entry is untouched"
    assert payload == {
        "name": "fake-skill-a",
        "cli": "codex",
        "before": True,
        "after": False,
        "changed": True,
        "needs_sync": True,
        "dry_run": False,
    }
    assert len(_backups(sandbox)) == 1
    assert SkillMaterializer(vault_data=sandbox.vault, home=sandbox.home).validate_manifest() == []


def test_target_on_adds_the_cli(sandbox):
    code, message, payload = set_skill_target(
        "fake-skill-a", "opencode", True, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    assert _entry(sandbox, "fake-skill-a")["targets"] == ["claude", "codex", "opencode"]
    assert payload["before"] is False
    assert payload["changed"] is True


def test_target_off_when_the_entry_has_no_targets_writes_the_explicit_others(sandbox):
    source = sandbox.skills_dir / "fake-skill-a"
    shutil.copytree(source, sandbox.skills_dir / "fake-no-targets")
    manifest = _manifest(sandbox)
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + "\n  fake-no-targets:\n    origin: vault\n",
        encoding="utf-8",
    )

    code, message, payload = set_skill_target(
        "fake-no-targets", "codex", False, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    assert _entry(sandbox, "fake-no-targets")["targets"] == ["claude", "antigravity", "opencode", "openclaw", "dsh"]
    assert payload["before"] is True, "no targets list means every CLI"


def test_target_already_in_that_state_writes_nothing(sandbox):
    before = _manifest(sandbox).read_text(encoding="utf-8")

    code, message, payload = set_skill_target(
        "fake-skill-a", "claude", True, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    assert payload["changed"] is False
    assert payload["needs_sync"] is False
    assert _manifest(sandbox).read_text(encoding="utf-8") == before
    assert _backups(sandbox) == []


def test_target_dry_run_writes_nothing(sandbox):
    before = sandbox.tree_snapshot()

    code, message, payload = set_skill_target(
        "fake-skill-a", "codex", False, dry_run=True, home=sandbox.home, vault_data=sandbox.vault,
    )

    assert code == 0, message
    assert payload["changed"] is True
    assert payload["dry_run"] is True
    assert sandbox.tree_snapshot() == before


def test_unknown_skill_and_cli_are_refused(sandbox):
    before = sandbox.tree_snapshot()

    code, message, payload = set_skill_target(
        "no-such-skill", "codex", False, home=sandbox.home, vault_data=sandbox.vault,
    )
    assert code == 2
    assert payload is None
    assert "no-such-skill" in message

    code, message, payload = set_skill_target(
        "fake-skill-a", "not-a-cli", False, home=sandbox.home, vault_data=sandbox.vault,
    )
    assert code == 2
    assert payload is None
    assert "not-a-cli" in message
    assert sandbox.tree_snapshot() == before


def test_the_command_is_wired_and_prints_json(sandbox, capsys):
    args = build_parser().parse_args(
        ["skill", "target", "fake-skill-a", "--cli", "codex", "off", "--json"],
    )

    assert args.func(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["name"] == "fake-skill-a"
    assert payload["cli"] == "codex"
    assert payload["changed"] is True
    assert _entry(sandbox, "fake-skill-a")["targets"] == ["claude"]
