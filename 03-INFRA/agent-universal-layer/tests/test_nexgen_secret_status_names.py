"""Only keys are asked for: not what the engine or the system provides, and Windows ignores letter case."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import deposit_env, i18n, secret_status  # noqa: E402
from nexgen_core.checks.mcp_manifest_checks import check_mcp_unresolved_refs  # noqa: E402

MANIFEST = """\
schema_version: 1
servers:
  files:
    transport: stdio
    command: fake-cmd
    args: ["${ProgramFiles}", "${AGENT_VAULT_DATA}", "${AGENT_ENGINE_ROOT}", "${HOME}"]
    env:
      API_KEY: "${Demo_Api_Key}"
      OTHER: "${ABSENT_DEMO_TOKEN}"
    targets: [claude]
"""


@pytest.fixture
def vault(tmp_path, monkeypatch):
    i18n.set_language("en")
    for name in ("AGENT_VAULT_DATA", "AGENT_ENGINE_ROOT", "HOME", "ProgramFiles", "PROGRAMFILES",
                 "Demo_Api_Key", "ABSENT_DEMO_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NEXGEN_SECRETS_ENV", str(tmp_path / "no-deposit.env"))
    manifest = tmp_path / "vault" / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(MANIFEST, encoding="utf-8")
    return tmp_path / "vault"


def test_status_asks_only_for_keys(vault):
    missing = [row["name"] for row in secret_status.status(vault)["missing"]]

    assert missing == ["ABSENT_DEMO_TOKEN", "Demo_Api_Key"]


def test_the_doctor_names_only_keys_too(vault, tmp_path):
    outcome = check_mcp_unresolved_refs(vault, tmp_path)

    assert "ABSENT_DEMO_TOKEN" in outcome.message
    for name in ("ProgramFiles", "AGENT_VAULT_DATA", "AGENT_ENGINE_ROOT", "HOME"):
        assert name not in outcome.message, name


def test_a_stored_key_counts_whatever_its_case_only_on_windows(vault, monkeypatch):
    monkeypatch.setattr(deposit_env, "read_deposit", lambda: {"DEMO_API_KEY": "x"})
    real = deposit_env.env_key

    for windows, still_missing in ((True, ["ABSENT_DEMO_TOKEN"]), (False, ["ABSENT_DEMO_TOKEN", "Demo_Api_Key"])):
        monkeypatch.setattr(deposit_env, "env_key", lambda name, _w=None, w=windows: real(name, w))
        assert [row["name"] for row in secret_status.status(vault)["missing"]] == still_missing
