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
        if args[:2] == ("workspace", "cleanup"):
            return _done(_rules())
        return _done(json.dumps({"result": {"servers": []}}))

    monkeypatch.setattr(orca_checks, "_run", run)

    outcomes = orca_checks.check_orca(home, _vault(tmp_path))

    assert [o.id for o in outcomes] == ["orca.cli", "orca.paired", "orca.mcp_duplicates", "orca.cleanup",
                                        "orca.instructions"]
    assert all(o.severity == Severity.OK for o in outcomes)
    assert "1.4.292" in outcomes[0].message


def _rules(*off):
    names = ("botWorkspaces", "merged", "unchanged", "inactive", "automationRuns", "orchestrationWorkers")
    return json.dumps({"result": {name: {"enabled": name not in off} for name in names}})


@pytest.mark.parametrize("reply, said", [(_rules("merged", "inactive"), "off for: merged."), ("{}", "did not say")])
def test_cleanup_rules_that_are_off_or_unknown_are_a_warning(monkeypatch, reply, said):
    monkeypatch.setattr(orca_checks, "_run", lambda *_a: _done(reply))

    outcome = orca_checks._cleanup("orca")

    assert outcome.severity == Severity.WARN and said in outcome.message


def test_the_keep_list_says_which_workspaces_it_no_longer_protects(monkeypatch):
    rows = [{"path": "/w/named", "displayName": "named"}, {"path": "/w/pinned", "isPinned": True}]
    monkeypatch.setattr(orca_checks.clean_keep, "load", lambda: ("/w", ))
    monkeypatch.setattr(orca_checks.orca_workspaces, "workspaces", lambda _binary: rows)

    [outcome] = orca_checks._keep_list("orca")

    assert outcome.severity == Severity.WARN and "named" in outcome.message and "pinned" not in outcome.message
    rows[0]["isPinned"] = True
    assert orca_checks._keep_list("orca") == []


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


# ------------------------------- the Linux unit that runs the Orca server


MANIFEST = """servers:
  vault-library:
    transport: http
    url: "${VAULT_LIBRARY_URL}"
    url_env: VAULT_LIBRARY_URL
    auth: {type: bearer, env: VAULT_LIBRARY_TOKEN}
    require_env: VAULT_LIBRARY_URL
"""

DECLARED = {"VAULT_LIBRARY_TOKEN"}


def _linux_home(tmp_path: Path, monkeypatch, exec_start: str = "/usr/local/bin/orca serve"):
    """A fake home with one user unit, the deposit, and the manifest that names its token."""
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    home = tmp_path / "home"
    unit = home / ".config" / "systemd" / "user" / "orca-serve.service"
    unit.parent.mkdir(parents=True)
    unit.write_text(f"[Service]\nExecStart={exec_start}\n", encoding="utf-8")
    deposit = home / ".config" / "nexgen" / "secrets.env"
    deposit.parent.mkdir(parents=True)
    deposit.write_text("export VAULT_LIBRARY_TOKEN=fake\n", encoding="utf-8")
    vault = tmp_path / "vault"
    manifest = vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(MANIFEST, encoding="utf-8")
    return home, vault


def _dropin(home: Path) -> Path:
    return home / ".config" / "systemd" / "user" / "orca-serve.service.d" / "10-nexgen-deposit.conf"


def test_an_orca_unit_without_the_deposit_dropin_is_a_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(orca_checks, "_linux", lambda: True)
    home, vault = _linux_home(tmp_path, monkeypatch)

    outcome = orca_checks.check_orca_secrets_deposit(home, vault)

    assert outcome.severity is Severity.WARN
    assert "401" in outcome.message
    assert "nexgen doctor --fix" in (outcome.action or "")
    assert "daemon-reload" in (outcome.action or "")


def test_the_fix_passes_only_the_declared_names_and_leaves_the_restart_to_the_person(tmp_path, monkeypatch):
    monkeypatch.setattr(orca_checks, "_linux", lambda: True)
    home, vault = _linux_home(tmp_path, monkeypatch)

    outcome = orca_checks.check_orca_secrets_deposit(home, vault, fix=True)

    text = _dropin(home).read_text(encoding="utf-8")
    assert text.startswith("[Service]\n")
    assert 'sed -nE "/^export[[:space:]]+VAULT_LIBRARY_TOKEN=/s/^export[[:space:]]+//p" ' in text
    assert f"{home / '.config' / 'nexgen' / 'secrets.env'} > %t/nexgen-secrets.env'" in text
    assert "EnvironmentFile=-%t/nexgen-secrets.env" in text
    # Only the name a rendered config references: a gate and a provider key have no expression.
    assert "VAULT_LIBRARY_URL" not in text
    assert 'sed -E "s/^export' not in text
    assert "ANTHROPIC_API_KEY" not in text
    assert "restart" in outcome.message.lower()
    assert "systemctl --user restart orca-serve.service" in outcome.message


def test_an_orca_unit_with_the_current_dropin_is_green(tmp_path, monkeypatch):
    monkeypatch.setattr(orca_checks, "_linux", lambda: True)
    home, vault = _linux_home(tmp_path, monkeypatch, exec_start="/usr/local/bin/orca-ide serve --port 8787")
    _dropin(home).parent.mkdir(parents=True)
    _dropin(home).write_text(orca_checks._deposit_dropin(home, DECLARED), encoding="utf-8")

    outcome = orca_checks.check_orca_secrets_deposit(home, vault)

    assert outcome.severity is Severity.OK


def test_a_dropin_that_no_longer_matches_the_manifest_is_stale(tmp_path, monkeypatch):
    """A new server naming a token changes the list, so the old drop-in is not current."""
    monkeypatch.setattr(orca_checks, "_linux", lambda: True)
    home, vault = _linux_home(tmp_path, monkeypatch)
    assert orca_checks.check_orca_secrets_deposit(home, vault, fix=True).severity is Severity.WARN
    assert orca_checks.check_orca_secrets_deposit(home, vault).severity is Severity.OK

    manifest = vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.write_text(
        MANIFEST
        + '  another:\n    transport: http\n    url: "http://127.0.0.1:9/mcp"\n'
          "    auth: {type: bearer, env: ANOTHER_TOKEN}\n",
        encoding="utf-8",
    )

    stale = orca_checks.check_orca_secrets_deposit(home, vault)

    assert stale.severity is Severity.WARN
    orca_checks.check_orca_secrets_deposit(home, vault, fix=True)
    assert "ANOTHER_TOKEN" in _dropin(home).read_text(encoding="utf-8")
    assert orca_checks.check_orca_secrets_deposit(home, vault).severity is Severity.OK


def test_a_unit_that_does_not_serve_orca_is_not_the_one(tmp_path, monkeypatch):
    monkeypatch.setattr(orca_checks, "_linux", lambda: True)
    home, vault = _linux_home(tmp_path, monkeypatch, exec_start="/usr/local/bin/orca pair devices")

    outcome = orca_checks.check_orca_secrets_deposit(home, vault)

    assert outcome.severity is Severity.OK
    assert "No user unit" in outcome.message


def test_a_machine_without_the_deposit_has_nothing_to_warn_about(tmp_path, monkeypatch):
    monkeypatch.setattr(orca_checks, "_linux", lambda: True)
    home, vault = _linux_home(tmp_path, monkeypatch)
    (home / ".config" / "nexgen" / "secrets.env").unlink()

    outcome = orca_checks.check_orca_secrets_deposit(home, vault)

    assert outcome.severity is Severity.OK
    assert "nothing to load" in outcome.message


def test_the_deposit_check_does_not_run_outside_linux(tmp_path, monkeypatch):
    monkeypatch.setattr(orca_checks, "_linux", lambda: False)
    home, vault = _linux_home(tmp_path, monkeypatch)

    outcome = orca_checks.check_orca_secrets_deposit(home, vault)

    assert outcome.severity is Severity.OK
    assert "Linux" in outcome.message
