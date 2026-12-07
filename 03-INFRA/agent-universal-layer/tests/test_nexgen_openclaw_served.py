"""OpenClaw is served like the other CLIs: MCP servers, skills and instructions, and nothing else.

What came back is what a person with OpenClaw on the machine sees when the 4.0 switches, plan, init and doctor run.
What stays removed (its guard plugin, the ACP bridge, adoption, the squad, quotas, Telegram) is not tested here,
because nothing of it exists.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n, openclaw_instructions  # noqa: E402
from nexgen_core.cli import main  # noqa: E402
from nexgen_core.paths import openclaw_config  # noqa: E402
from nexgen_core.plan import build_sync_plan  # noqa: E402


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _canon(sandbox) -> Path:
    canon = sandbox.ul / "instructions" / "AGENTS.md"
    canon.parent.mkdir(parents=True, exist_ok=True)
    canon.write_text("# Canonical rules\n", encoding="utf-8")
    return canon


def _install_openclaw(sandbox, *, agents: dict | None = None) -> Path:
    """The configuration OpenClaw writes itself the first time it is set up, and one agent workspace."""
    config = openclaw_config(sandbox.home)
    config.parent.mkdir(parents=True, exist_ok=True)
    data = {"agents": {"defaults": {"workspace": str(sandbox.home / "ws")}, "entries": agents or {"main": {}}}}
    config.write_text(json.dumps(data), encoding="utf-8")
    (sandbox.home / "ws").mkdir(exist_ok=True)
    return sandbox.home / "ws" / "AGENTS.md"


def _mount_eagerly(sandbox) -> None:
    manifest = sandbox.mcp_dir / "manifest.yaml"
    eager = "    exposure: eager\n    command: fake-cmd"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace("    command: fake-cmd", eager, 1), encoding="utf-8")


def _run(capsys, *argv: str) -> tuple[int, dict]:
    code = main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_the_block_goes_on_top_and_the_persons_text_is_kept(sandbox):
    target = _install_openclaw(sandbox)
    canon = _canon(sandbox)
    target.write_text("# My manual\nKeep this.\n", encoding="utf-8")

    actions = openclaw_instructions.align_instructions(_Runner(sandbox))

    text = target.read_text(encoding="utf-8")
    assert actions and "aligned" in actions[0]
    assert text.startswith(openclaw_instructions.BLOCK_BEGIN) and str(canon) in text
    assert text.endswith("# My manual\nKeep this.\n")
    backups = [path for path in target.parent.iterdir() if path.name.startswith("AGENTS.md") and path != target]
    saved = "# My manual\nKeep this.\n"
    assert backups and backups[0].read_text(encoding="utf-8") == saved, "a backup is taken first"


def test_a_second_pass_changes_nothing(sandbox):
    target = _install_openclaw(sandbox)
    _canon(sandbox)
    target.write_text("mine\n", encoding="utf-8")
    openclaw_instructions.align_instructions(_Runner(sandbox))
    first = target.read_bytes()

    assert openclaw_instructions.align_instructions(_Runner(sandbox)) == []
    assert target.read_bytes() == first


def test_a_crlf_file_stays_crlf(sandbox):
    target = _install_openclaw(sandbox)
    _canon(sandbox)
    target.write_bytes(b"line one\r\nline two\r\n")

    openclaw_instructions.align_instructions(_Runner(sandbox))

    raw = target.read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")


def test_a_half_written_block_is_reported_and_left_alone(sandbox):
    target = _install_openclaw(sandbox)
    _canon(sandbox)
    target.write_text(openclaw_instructions.BLOCK_BEGIN + "\nmine\n", encoding="utf-8")

    actions = openclaw_instructions.align_instructions(_Runner(sandbox))

    assert any("markers are incomplete" in action for action in actions)
    assert target.read_text(encoding="utf-8") == openclaw_instructions.BLOCK_BEGIN + "\nmine\n"


def test_a_machine_without_openclaw_gets_no_file_and_no_finding(sandbox):
    _canon(sandbox)

    assert openclaw_instructions.align_instructions(_Runner(sandbox)) == []
    assert openclaw_instructions.check_openclaw_instructions(sandbox.vault, sandbox.home) is None
    assert not (sandbox.home / ".openclaw").exists()
    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()
    assert "OpenClaw" not in json.dumps(payload)


def test_the_doctor_check_sees_a_missing_block_and_then_an_aligned_one(sandbox):
    from nexgen_core.report import Severity

    target = _install_openclaw(sandbox)
    _canon(sandbox)
    target.write_text("mine\n", encoding="utf-8")

    before = openclaw_instructions.check_openclaw_instructions(sandbox.vault, sandbox.home)
    assert before.severity == Severity.WARN and "nexgen sync" in before.action
    openclaw_instructions.align_instructions(_Runner(sandbox))
    after = openclaw_instructions.check_openclaw_instructions(sandbox.vault, sandbox.home)
    assert after.severity == Severity.OK


def test_an_agent_that_pins_its_own_workspace_gets_the_block_there(sandbox):
    own = sandbox.home / "own"
    own.mkdir()
    _install_openclaw(sandbox, agents={"main": {}, "side": {"workspace": str(own)}})
    _canon(sandbox)

    openclaw_instructions.align_instructions(_Runner(sandbox))

    assert openclaw_instructions.BLOCK_BEGIN in (own / "AGENTS.md").read_text(encoding="utf-8")
    assert openclaw_instructions.BLOCK_BEGIN in (sandbox.home / "ws" / "AGENTS.md").read_text(encoding="utf-8")


def test_mcp_target_aligns_openclaw_and_says_applied(sandbox, capsys):
    _install_openclaw(sandbox)
    _mount_eagerly(sandbox)

    code, reply = _run(capsys, "mcp", "target", "fake-stdio-tool", "--cli", "openclaw", "on")

    assert code == 0, reply
    assert reply["applied"] is True and reply["needs_sync"] is False
    servers = json.loads(openclaw_config(sandbox.home).read_text(encoding="utf-8"))["mcp"]["servers"]
    assert "fake-stdio-tool" in servers


def test_the_switch_without_openclaw_writes_nothing(sandbox, capsys):
    code, reply = _run(capsys, "mcp", "target", "fake-stdio-tool", "--cli", "openclaw", "on")

    assert code == 0, reply
    assert not openclaw_config(sandbox.home).exists()


def test_a_skill_switch_is_accepted_and_the_view_is_the_shared_folder(sandbox, capsys):
    code, reply = _run(capsys, "skills", "target", "fake-skill-a", "--cli", "openclaw", "on")

    assert code == 0, reply
    assert reply["applied"] is True
    assert (sandbox.home / ".agents" / "skills" / "fake-skill-a").exists()


def test_the_plan_has_a_row_and_a_line_about_the_reminders(sandbox):
    _install_openclaw(sandbox)

    payload = build_sync_plan(home=sandbox.home, vault_data=sandbox.vault).to_dict()

    assert "openclaw" in payload["per_cli"]
    lines = [line for line in payload["not_checked"] if line.startswith("[save reminders] openclaw:")]
    assert len(lines) == 1 and "Save by hand" in lines[0]


def test_init_finds_openclaw_by_the_file_it_writes_itself(sandbox):
    from nexgen_core.bootstrap import detect_clis

    assert "openclaw" not in detect_clis(sandbox.home)
    _install_openclaw(sandbox)
    assert "openclaw" in detect_clis(sandbox.home)


def test_the_drift_check_reads_openclaw_only_where_it_is(sandbox):
    from nexgen_core.checks.mcp_render_checks import check_mcp_configs_rendered, check_mcp_content_drift

    assert "openclaw" not in check_mcp_configs_rendered(sandbox.vault, sandbox.home).message
    _install_openclaw(sandbox)
    _mount_eagerly(sandbox)
    main(["mcp", "target", "fake-stdio-tool", "--cli", "openclaw", "on", "--no-sync"])

    assert "openclaw" in check_mcp_content_drift(sandbox.vault, sandbox.home).message


class _Runner:
    """The two things the guard step reads from its runner."""

    def __init__(self, sandbox) -> None:
        self.home = sandbox.home
        self.vault_data = sandbox.vault
