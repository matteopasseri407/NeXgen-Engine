"""`nexgen plan --json`: alignment per CLI, not only for the machine as a whole.

A bot asked "is Codex aligned?" could not answer: the plan said what apply
would do, but not which CLI each line belonged to. `per_cli` adds one row per
CLI with the lines that concern it; the existing fields do not change.
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.mcp_placement import CLIS  # noqa: E402
from nexgen_core.plan import build_sync_plan  # noqa: E402


def test_every_cli_has_a_row(sandbox):
    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    assert set(payload["per_cli"]) == set(CLIS)
    for row in payload["per_cli"].values():
        assert set(row) == {"aligned", "diff"}
        assert isinstance(row["aligned"], bool)
        assert isinstance(row["diff"], list)
        assert all(isinstance(line, str) for line in row["diff"])


def test_the_existing_fields_keep_their_names(sandbox):
    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    assert {
        "engine_version", "vault", "branch", "commit", "drift", "git_notes",
        "planned_actions", "in_sync", "needs_attention", "not_checked", "per_cli", "memory",
    } == set(payload)


def test_a_skill_targeted_at_a_cli_appears_in_that_cli_diff(sandbox):
    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    claude_lines = "\n".join(payload["per_cli"]["claude"]["diff"])
    assert "fake-skill-a" in claude_lines
    assert payload["per_cli"]["claude"]["aligned"] is False
    antigravity_lines = "\n".join(payload["per_cli"]["antigravity"]["diff"])
    assert "fake-skill-a" not in antigravity_lines


def test_after_a_render_and_a_skill_sync_every_cli_is_aligned(sandbox):
    from nexgen_core.renderer import McpRenderer
    from nexgen_core.skills import SkillMaterializer

    McpRenderer(vault_data=sandbox.vault, home=sandbox.home).render_all(write=True)
    SkillMaterializer(vault_data=sandbox.vault, home=sandbox.home).materialize(apply=True)

    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    for cli in CLIS:
        assert payload["per_cli"][cli]["aligned"] is True, (cli, payload["per_cli"][cli]["diff"])
        assert payload["per_cli"][cli]["diff"] == []
