"""The old name `nexgen-secrets` keeps reaching the manager a person's own Vault carries.

Everything runs on a fake home and a fake Vault. The "manager of its own" is a small program that prints the
arguments it was given, so the test sees which manager answered without touching any real deposit.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n, shims  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks import secrets_manager_checks  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import main  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import Severity  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.secrets_store import legacy  # noqa: E402 - sys.path shim for cloned checkout

SUFFIX = ".cmd" if sys.platform == "win32" else ""


@pytest.fixture(autouse=True)
def fake_home(tmp_path, monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_VAULT_PATH", str(tmp_path / "vault"))
    monkeypatch.delenv("AGENT_VAULT_DATA", raising=False)
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "home"))
    i18n.set_language("en")
    yield tmp_path
    i18n.set_language(None)


def _own_manager(vault: Path) -> Path:
    """A manager of the Vault's own: it prints its arguments, nothing else."""
    script = vault / "03-INFRA" / "scripts" / "nexgen-secrets.py"
    script.parent.mkdir(parents=True)
    script.write_text("import sys\nprint('OWN-MANAGER', *sys.argv[1:])\n", encoding="utf-8")
    return script


def test_the_old_name_runs_the_vault_manager_when_the_vault_has_one(fake_home, capfd):
    _own_manager(fake_home / "vault")
    assert main(["secrets-legacy", "get", "FAKE_NAME", "--json"]) == 0
    assert capfd.readouterr().out.strip() == "OWN-MANAGER get FAKE_NAME --json"


def test_the_vault_manager_exit_code_is_the_old_names_exit_code(fake_home):
    script = _own_manager(fake_home / "vault")
    script.write_text("raise SystemExit(7)\n", encoding="utf-8")
    assert main(["secrets-legacy", "list"]) == 7


def test_without_a_manager_of_its_own_the_old_name_is_the_engines(fake_home, monkeypatch):
    seen: list[list[str]] = []
    import nexgen_core.cli as cli

    monkeypatch.setattr(cli, "main", lambda argv: seen.append(list(argv)) or 0)
    assert legacy.dispatch(["list", "--json"]) == 0
    assert seen == [["secret", "list", "--json"]]


def test_nexgen_secret_is_always_the_engines_even_with_a_vault_manager(fake_home, capfd):
    _own_manager(fake_home / "vault")
    main(["secret", "list"])
    assert "OWN-MANAGER" not in capfd.readouterr().out


def test_the_alias_is_a_hidden_verb_that_the_launcher_forwards(fake_home):
    assert shims.LEGACY_ALIASES["nexgen-secrets"] == ["secrets-legacy"]


def test_sync_leaves_the_vaults_own_launcher_for_the_old_name_alone(fake_home):
    bin_dir = fake_home / "bin"
    bin_dir.mkdir()
    own = bin_dir / f"nexgen-secrets{SUFFIX}"
    own.write_text("#!/usr/bin/env sh\nexec python3 vault-secrets.py \"$@\"\n", encoding="utf-8")
    changed: list[str] = []
    shims.install_shims(scripts_dir=SCRIPTS_DIR, bin_dir=bin_dir, home=fake_home, changed=changed)
    assert own.read_text(encoding="utf-8").startswith("#!/usr/bin/env sh\nexec python3 vault-secrets.py")
    assert str(own) not in changed


def test_without_a_launcher_of_its_own_sync_writes_the_engines_for_the_old_name(fake_home):
    bin_dir = fake_home / "bin"
    shims.install_shims(scripts_dir=SCRIPTS_DIR, bin_dir=bin_dir, home=fake_home)
    assert "secrets-legacy" in (bin_dir / f"nexgen-secrets{SUFFIX}").read_text(encoding="utf-8")


def test_the_doctor_says_once_that_the_machine_uses_its_own_manager(fake_home):
    vault = fake_home / "vault"
    _own_manager(vault)
    outcome = secrets_manager_checks.check_own_manager(vault)
    assert outcome is not None and outcome.severity is Severity.OK
    assert "nexgen secret" in outcome.message and "own Vault" in outcome.message


def test_the_doctor_is_silent_without_a_manager_of_the_vaults_own(fake_home):
    assert secrets_manager_checks.check_own_manager(fake_home / "vault") is None
