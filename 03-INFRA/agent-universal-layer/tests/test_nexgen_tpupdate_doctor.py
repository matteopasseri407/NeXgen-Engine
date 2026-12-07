"""What the doctor and `nexgen info` say about third-party updates: the last one, and a duplicated declaration."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core import thirdparty_summary as summary  # noqa: E402
from nexgen_core.checks.manifest_duplicates import check_duplicate_entries  # noqa: E402
from nexgen_core.checks.thirdparty_checks import check_thirdparty_last_update  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402

DIRS = ("03-INFRA", "agent-universal-layer")


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _vault(tmp_path: Path, mcp: str, skills: str = "schema_version: 1\nskills: {}\n") -> Path:
    vault = tmp_path / "vault"
    (vault.joinpath(*DIRS, "mcp")).mkdir(parents=True)
    (vault.joinpath(*DIRS, "skills")).mkdir(parents=True)
    vault.joinpath(*DIRS, "mcp", "manifest.yaml").write_text(mcp, encoding="utf-8")
    vault.joinpath(*DIRS, "skills", "skills.manifest.yaml").write_text(skills, encoding="utf-8")
    return vault


TWICE = (
    "schema_version: 1\n"
    "servers:\n"
    "  outlook:\n"
    "    command: npx\n"
    "    args: [\"-y\", \"@mcp-z/mcp-outlook@2.2.3\"]\n"
    "  other:\n"
    "    command: npx\n"
    "  outlook:\n"
    "    command: npx\n"
    "    args: [\"-y\", \"@softeria/ms-365-mcp-server@0.171.0\"]\n"
)


def test_a_server_declared_twice_is_named_with_both_lines(tmp_path: Path):
    before = TWICE
    vault = _vault(tmp_path, TWICE)
    outcome = check_duplicate_entries(vault)
    assert outcome.severity == Severity.WARN
    assert "'outlook'" in outcome.message and "lines 3 and 8" in outcome.message
    assert vault.joinpath(*DIRS, "mcp", "manifest.yaml").read_text(encoding="utf-8") == before  # reported, never rewritten


def test_a_skill_declared_twice_is_found_in_the_skills_manifest(tmp_path: Path):
    skills = "schema_version: 1\nskills:\n  a:\n    origin: github\n  b:\n    origin: github\n  a:\n    origin: github\n"
    outcome = check_duplicate_entries(_vault(tmp_path, "schema_version: 1\nservers: {}\n", skills))
    assert outcome.severity == Severity.WARN and "'a'" in outcome.message and "lines 3 and 7" in outcome.message
    assert "skills.manifest.yaml" in outcome.message


def test_clean_manifests_and_a_broken_one_do_not_raise_the_alarm(tmp_path: Path):
    assert check_duplicate_entries(_vault(tmp_path, "schema_version: 1\nservers:\n  a: {}\n  b: {}\n")).severity == Severity.OK
    broken = tmp_path / "broken"
    assert check_duplicate_entries(_vault(broken, "servers: [unclosed\n")).severity == Severity.OK


def test_the_doctor_registers_both_new_checks(tmp_path: Path):
    from nexgen_core import doctor

    registered: list[str] = []
    doc = doctor.Doctor(vault_data=_vault(tmp_path, TWICE), state_dir=tmp_path / "state", home=tmp_path / "home")
    doctor._thirdparty_checks(lambda check_id, produce, resource=None: registered.append(check_id), doc)
    assert {"thirdparty.last_update", "manifest.duplicate_entries"} <= set(registered)


def test_the_last_update_line_says_when_how_many_moved_and_how_many_wait(tmp_path: Path):
    state = tmp_path / "state"
    assert check_thirdparty_last_update(state).message == "No third-party update has been recorded on this machine yet."
    run = summary.empty(1.0)
    run["updated"] = [{"name": "a", "kind": "mcp", "from": "1", "to": "2"}]
    run["waiting"] = [{"name": "b", "kind": "mcp", "from": "1", "to": "2", "reason": "r", "command": "c"}] * 2
    summary.record(state, run)
    outcome = check_thirdparty_last_update(state)
    assert outcome.severity == Severity.OK
    assert outcome.message.endswith("ago: 1 updated, 2 waiting.")


def test_a_put_back_item_makes_the_last_update_line_a_warning(tmp_path: Path):
    state = tmp_path / "state"
    run = summary.empty(1.0)
    run["rolled_back"] = [{"name": "a", "kind": "mcp", "reason": "it did not start"}]
    summary.record(state, run)
    outcome = check_thirdparty_last_update(state)
    assert outcome.severity == Severity.WARN and "1 put back" in outcome.message


def test_info_carries_the_last_update_and_names_the_new_commands(tmp_path: Path):
    from nexgen_core import extensions, info_notes

    vault = _vault(tmp_path, "schema_version: 1\nservers: {}\n")
    state = tmp_path / "state"
    run = summary.empty(1.0)
    run["updated"] = [{"name": "a", "kind": "mcp", "from": "1", "to": "2"}]
    summary.record(state, run)
    data = extensions.collect(home=tmp_path / "home", vault_data=vault, engine_root=tmp_path / "engine", state_dir=state)
    assert data["last_update"]["updated"][0]["name"] == "a"
    stale = {**data, "mcp": [{"update": {"state": "stale"}, "name": "x"}]}
    lines = [text for text, _kind in info_notes.update_footer(stale)]
    assert any("nexgen skills update" in line and "nexgen mcp update" in line for line in lines)
    assert any(line.startswith("Last third-party update") and "1 updated" in line for line in lines)
    assert not any("bump" in line for line in lines)
