"""The one line about the memory in `nexgen doctor` and `nexgen plan`, and `nexgen memory status`."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import doctor  # noqa: E402
from nexgen_core.cli import engine as engine_cli  # noqa: E402
from nexgen_core.cli import memory_cmds  # noqa: E402
from nexgen_core.memory import record  # noqa: E402


def _minimal(monkeypatch) -> None:
    monkeypatch.setattr(record, "current", lambda home=None: record.Memory(record.MINIMAL, recorded=True))


def test_the_plan_says_the_form_in_one_line_and_in_json(sandbox, monkeypatch, capsys):
    _minimal(monkeypatch)

    engine_cli.cmd_plan(SimpleNamespace(check=False, json=True))
    memory = json.loads(capsys.readouterr().out)["memory"]
    engine_cli.cmd_plan(SimpleNamespace(check=False, json=False))

    assert memory["form"] == "minimal" and memory["complete"] is False and memory["missing"]
    assert memory["message"] in capsys.readouterr().out


class _NoChecks:
    deadline_seconds = None

    def __init__(self) -> None:
        self.vault_data, self.engine_root, self.home = Path("nowhere"), Path("nowhere"), None

    def run_diagnostics(self, apply_remedies=False):
        from nexgen_core.report import Report

        return Report()


def test_the_doctor_adds_the_line_as_a_note_and_never_to_its_summary(sandbox, monkeypatch):
    _minimal(monkeypatch)
    monkeypatch.setattr(doctor, "Doctor", _NoChecks)
    monkeypatch.setattr(doctor, "companion_skill_notes", lambda vault, engine: [])

    full, short = doctor.diagnose(), doctor.diagnose(summary=True)

    assert any("minimal" in str(note) for note in full.notes)
    assert not short.notes and not full.outcomes


def test_the_memory_line_works_with_a_doctor_that_names_no_home(sandbox, monkeypatch):
    """The notes need the vault and the engine; a doctor without a home of its own still gets its report."""
    from nexgen_core.report import Report

    _minimal(monkeypatch)
    monkeypatch.setattr(doctor, "Doctor", lambda: SimpleNamespace(
        run_diagnostics=lambda **kwargs: Report(), vault_data=Path("nowhere"), engine_root=Path("nowhere")))
    monkeypatch.setattr(doctor, "companion_skill_notes", lambda vault, engine: [])

    assert any("minimal" in str(note) for note in doctor.diagnose().notes)


def test_memory_status_fails_when_the_local_memory_does_not_start(sandbox, monkeypatch, capsys):
    _minimal(monkeypatch)
    monkeypatch.setattr(memory_cmds, "probe", lambda vault, engine: (False, "did not start"))

    code = memory_cmds.cmd_status(SimpleNamespace(json=True))
    payload = json.loads(capsys.readouterr().out)

    assert code == 1 and payload["ok"] is False and payload["error"] and payload["remedy"]


def test_memory_status_starts_nothing_for_a_memory_on_a_server(sandbox, monkeypatch, capsys):
    monkeypatch.setattr(record, "current", lambda home=None: record.Memory(record.SERVER, recorded=True))
    monkeypatch.setattr(memory_cmds, "probe", lambda vault, engine: (_ for _ in ()).throw(AssertionError("started")))

    assert memory_cmds.cmd_status(SimpleNamespace(json=False)) == 0
    assert "server" in capsys.readouterr().out


def test_the_doctor_asks_for_no_server_key_when_the_memory_is_on_this_computer(tmp_path, monkeypatch):
    """The manifest still declares the server connector: this computer replaces it, so its keys are not missing."""
    from nexgen_core.checks import mcp_manifest_checks, security_checks
    from nexgen_core.memory import local
    from nexgen_core.report import Severity

    manifest = tmp_path / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("""\
servers:
  vault-library:
    transport: http
    url: ${VAULT_LIBRARY_URL}
    require_env: VAULT_LIBRARY_URL
    auth: {type: bearer, env: VAULT_LIBRARY_TOKEN}
    targets: [claude]
""", encoding="utf-8")
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    for name in ("VAULT_LIBRARY_URL", "VAULT_LIBRARY_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(security_checks, "_machine_gives", lambda name, home: False)
    local.connect(tmp_path)

    assert mcp_manifest_checks.check_mcp_unresolved_refs(tmp_path, tmp_path).severity == Severity.OK
    monkeypatch.setenv("VAULT_LIBRARY_URL", "https://left-over.example.com/mcp")
    assert security_checks.check_tokens_in_env(tmp_path, tmp_path).severity == Severity.OK
