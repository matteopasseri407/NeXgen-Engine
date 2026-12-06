"""The four facts the doctor reads from the Orca installation beside this engine."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.checks import orca_checks  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402


def _done(stdout: str = "", returncode: int = 0) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(["orca"], returncode, stdout, "")


def _vault(tmp_path: Path, servers: str = "vault-library:\n    command: python\n") -> Path:
    vault = tmp_path / "vault"
    manifest = vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(f"servers:\n  {servers}", encoding="utf-8")
    return vault


@pytest.fixture(autouse=True)
def _english():
    import nexgen_core.i18n as i18n

    i18n.set_language("en")
    try:
        yield
    finally:
        i18n.set_language(None)


def test_without_orca_every_fact_is_a_silent_ok(tmp_path, monkeypatch):
    monkeypatch.setattr(orca_checks, "_binary", lambda: None)

    outcomes = orca_checks.check_orca(tmp_path / "home", _vault(tmp_path))

    assert [(o.id, o.severity) for o in outcomes] == [("orca.cli", Severity.OK)]
    assert "not installed" in outcomes[0].message


def test_a_screen_reader_named_orca_is_not_the_ide_cli(tmp_path, monkeypatch):
    """GNOME Orca prints `Orca 46.1`: two parts, so it can never be the 1.4.292 IDE."""
    monkeypatch.setattr(orca_checks, "_binary", lambda: "/usr/bin/orca")
    monkeypatch.setattr(orca_checks, "_run", lambda *_a: _done("Orca 46.1\n"))

    outcomes = orca_checks.check_orca(tmp_path / "home", _vault(tmp_path))

    assert [(o.id, o.severity) for o in outcomes] == [("orca.cli", Severity.OK)]
    assert "not installed" in outcomes[0].message


def test_the_four_facts_are_green_on_a_working_machine(tmp_path, monkeypatch):
    home = tmp_path / "home"
    copy = home / ".orca" / "acp-instructions-folders" / "session-1" / "AGENTS.md"
    copy.parent.mkdir(parents=True)
    copy.write_text("short\n", encoding="utf-8")
    monkeypatch.setattr(orca_checks, "_binary", lambda: "orca")

    def run(_binary, *args):
        if args == ("--version",):
            return _done("1.4.292\n")
        if args == ("pair", "devices", "--json"):
            return _done(json.dumps({"result": {"devices": [{"deviceId": "a"}]}}))
        return _done(json.dumps({"result": {"servers": []}}))

    monkeypatch.setattr(orca_checks, "_run", run)

    outcomes = orca_checks.check_orca(home, _vault(tmp_path))

    assert [o.id for o in outcomes] == ["orca.cli", "orca.paired", "orca.mcp_duplicates", "orca.instructions"]
    assert all(o.severity == Severity.OK for o in outcomes)
    assert "1.4.292" in outcomes[0].message


def test_an_unpaired_machine_is_a_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(orca_checks, "_binary", lambda: "orca")
    monkeypatch.setattr(orca_checks, "_run", lambda _b, *a: _done(
        "1.4.292\n" if a == ("--version",) else json.dumps({"result": {"devices": []}})
    ))

    outcomes = orca_checks.check_orca(tmp_path / "home", _vault(tmp_path))

    paired = next(o for o in outcomes if o.id == "orca.paired")
    assert paired.severity == Severity.WARN
    assert "telephone" in paired.message


def test_a_server_the_manifest_also_declares_is_a_duplicate(tmp_path, monkeypatch):
    monkeypatch.setattr(orca_checks, "_binary", lambda: "orca")

    def run(_binary, *args):
        if args == ("--version",):
            return _done("1.4.292\n")
        if args == ("pair", "devices", "--json"):
            return _done(json.dumps({"result": {"devices": [{"deviceId": "a"}]}}))
        return _done(json.dumps({"result": {"servers": [{"id": "x", "name": "vault-library"}]}}))

    monkeypatch.setattr(orca_checks, "_run", run)

    outcomes = orca_checks.check_orca(tmp_path / "home", _vault(tmp_path))

    duplicates = next(o for o in outcomes if o.id == "orca.mcp_duplicates")
    assert duplicates.severity == Severity.WARN
    assert "vault-library" in duplicates.message


def test_an_instruction_copy_past_the_tightest_limit_is_a_warning(tmp_path, monkeypatch):
    home = tmp_path / "home"
    copy = home / ".orca" / "acp-instructions-folders" / "session-1" / "AGENTS.md"
    copy.parent.mkdir(parents=True)
    copy.write_bytes(b"x" * (24000 + 1))
    monkeypatch.setattr(orca_checks, "_binary", lambda: "orca")

    def run(_binary, *args):
        if args == ("--version",):
            return _done("1.4.292\n")
        if args == ("pair", "devices", "--json"):
            return _done(json.dumps({"result": {"devices": [{"deviceId": "a"}]}}))
        return _done(json.dumps({"result": {"servers": []}}))

    monkeypatch.setattr(orca_checks, "_run", run)

    outcomes = orca_checks.check_orca(home, _vault(tmp_path))

    instructions = next(o for o in outcomes if o.id == "orca.instructions")
    assert instructions.severity == Severity.WARN
    assert "24000" in instructions.message


def test_a_command_that_does_not_answer_is_a_warning_not_an_exception(tmp_path, monkeypatch):
    monkeypatch.setattr(orca_checks, "_binary", lambda: "orca")
    monkeypatch.setattr(orca_checks, "_run", lambda _b, *a: _done("1.4.292\n") if a == ("--version",) else None)

    outcomes = orca_checks.check_orca(tmp_path / "home", _vault(tmp_path))

    assert next(o for o in outcomes if o.id == "orca.paired").severity == Severity.WARN
    assert next(o for o in outcomes if o.id == "orca.mcp_duplicates").severity == Severity.WARN
