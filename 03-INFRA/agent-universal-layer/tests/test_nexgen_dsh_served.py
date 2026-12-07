"""DeepSeek Harness takes part in everything the 4.0 does for every CLI.

The switches say `applied`, the plan has a row for it and says why it carries no save reminder, `init` finds
it without a PATH entry, the skill view is the shared `~/.agents/skills` DSH reads, and a machine without the
harness gets no finding and no file.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core.cli import main  # noqa: E402
from nexgen_core.paths import dsh_profile_patch  # noqa: E402
from nexgen_core.plan import build_sync_plan  # noqa: E402


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _install_dsh(sandbox) -> Path:
    """What the app leaves on first launch, and the profile patch its Settings page keeps."""
    home = sandbox.home / ".dsh"
    home.mkdir(parents=True, exist_ok=True)
    (home / ".anonymous-user-id").write_text("anon-1\n", encoding="utf-8")
    patch = dsh_profile_patch(sandbox.home)
    patch.parent.mkdir(parents=True, exist_ok=True)
    patch.write_text("# the person's own layer\n[]\n", encoding="utf-8")
    return patch


def _mount_eagerly(sandbox) -> None:
    """The fixture's servers carry no exposure, so none is mounted anywhere: this one is, by name."""
    manifest = sandbox.mcp_dir / "manifest.yaml"
    text = manifest.read_text(encoding="utf-8")
    eager = "    exposure: eager\n    command: fake-cmd"
    manifest.write_text(text.replace("    command: fake-cmd", eager, 1), encoding="utf-8")


def _run(capsys, *argv: str) -> tuple[int, dict]:
    code = main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_mcp_target_aligns_the_harness_patch_and_says_applied(sandbox, capsys):
    patch = _install_dsh(sandbox)
    _mount_eagerly(sandbox)

    code, reply = _run(capsys, "mcp", "target", "fake-stdio-tool", "--cli", "dsh", "on")

    assert code == 0, reply
    assert reply["applied"] is True and reply["needs_sync"] is False
    assert "fake-stdio-tool" in patch.read_text(encoding="utf-8")


def test_the_switch_on_a_machine_without_the_harness_writes_nothing(sandbox, capsys):
    code, reply = _run(capsys, "mcp", "target", "fake-stdio-tool", "--cli", "dsh", "on")

    assert code == 0, reply
    assert not (sandbox.home / ".dsh").exists()


def test_the_plan_has_a_row_for_the_harness(sandbox):
    _install_dsh(sandbox)

    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    assert "dsh" in payload["per_cli"]
    assert set(payload["per_cli"]["dsh"]) == {"aligned", "diff"}


def test_the_plan_says_the_harness_carries_no_save_reminder(sandbox):
    _install_dsh(sandbox)

    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    lines = [line for line in payload["not_checked"] if line.startswith("[save reminders] dsh:")]
    assert len(lines) == 1 and "save by hand" in lines[0]


def test_a_machine_without_the_harness_gets_no_reminder_line_and_no_finding(sandbox):
    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    text = json.dumps(payload)
    assert "[save reminders]" not in text
    assert "DeepSeek" not in text


def test_init_finds_the_harness_by_its_own_footprint(sandbox):
    from nexgen_core.bootstrap import detect_clis

    assert "dsh" not in detect_clis(sandbox.home)
    _install_dsh(sandbox)
    assert "dsh" in detect_clis(sandbox.home)


def test_the_skill_view_is_the_shared_folder_the_harness_reads(sandbox):
    from nexgen_core.skills import SkillMaterializer

    mat = SkillMaterializer(vault_data=sandbox.vault, home=sandbox.home)

    assert mat.dirs_by_target["dsh"] == (sandbox.home / ".agents" / "skills",)


def test_a_skill_switch_for_the_harness_is_accepted_and_applied(sandbox, capsys):
    code, reply = _run(capsys, "skills", "target", "fake-skill-a", "--cli", "dsh", "on")

    assert code == 0, reply
    assert reply["changed"] is True and reply["applied"] is True
    assert (sandbox.home / ".agents" / "skills" / "fake-skill-a").exists()


def test_the_drift_check_reads_the_patch_only_where_the_harness_is(sandbox):
    from nexgen_core.checks.mcp_render_checks import check_mcp_configs_rendered, check_mcp_content_drift

    assert "dsh" not in check_mcp_configs_rendered(sandbox.vault, sandbox.home).message
    patch = _install_dsh(sandbox)
    _mount_eagerly(sandbox)
    main(["mcp", "target", "fake-stdio-tool", "--cli", "dsh", "on", "--no-sync"])

    drift = check_mcp_content_drift(sandbox.vault, sandbox.home)
    assert "dsh" in drift.message, drift.message
    assert patch.read_text(encoding="utf-8").count("fake-stdio-tool") == 0


def test_the_plan_says_which_profiles_are_served_and_which_do_not_exist_yet(sandbox):
    patch = _install_dsh(sandbox)
    acp = patch.parent.parent / "acp" / "cordis.patch.yml"
    acp.parent.mkdir()
    acp.write_text("[]\n", encoding="utf-8")

    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    lines = [line for line in payload["not_checked"] if line.startswith("[profiles] dsh:")]
    assert len(lines) == 1
    assert "served: desktop, acp" in lines[0]
    assert "not created yet: web, sdk, headless" in lines[0]
    assert "sdk-minimal" in lines[0]


def test_a_machine_without_the_harness_gets_no_profile_line(sandbox):
    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    assert not [line for line in payload["not_checked"] if "[profiles]" in line]


def test_the_reminder_line_says_why_the_harness_has_no_hook(sandbox):
    _install_dsh(sandbox)

    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    line = next(line for line in payload["not_checked"] if line.startswith("[save reminders] dsh:"))
    assert "optional package" in line and "save by hand" in line
