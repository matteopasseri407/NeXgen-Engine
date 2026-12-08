"""The key of a local model's server reaches the commands and the chat bot without anyone copying it.

Strata's files, Unsloth and the store are pretend ones under the test's directory; the keys are invented.
"""
from __future__ import annotations

import json

import pytest

from local_engines_box import Box
from nexgen_core import deposit_env, i18n, key_files, local_chat, local_keys
from nexgen_core.checks.local_models_checks import check_local_models
from nexgen_core.cli import engine as engine_cmds
from nexgen_core.report import Severity
from nexgen_core.secrets_store import operations
from nexgen_core.secrets_store import layout as store_layout
from nexgen_local.models_config import load_models
from test_nexgen_secrets_store import REAL_AGE, _install_stand_in_for_age

ADAPTER = {"chat": "opencode-adapter"}


@pytest.fixture
def box(tmp_path, monkeypatch):
    for name, value in (("KNOWLEDGE_VAULT_PATH", "vault"), ("NEXGEN_SECRETS_KEY_DIR", "keys"),
                        ("NEXGEN_SECRETS_ENV", "deposit/secrets.env"), ("OPENCODE_AUTH_JSON", "auth.json"),
                        ("AGENT_SYNC_LOCK_FILE", "lock")):
        monkeypatch.setenv(name, str(tmp_path / value))
    monkeypatch.setenv("NEXGEN_SECRETS_HOST", "test-host")
    monkeypatch.delenv("AGENT_VAULT_DATA", raising=False)
    monkeypatch.delenv("STRATA_API_KEY", raising=False)
    if not REAL_AGE:
        _install_stand_in_for_age(monkeypatch)
    i18n.set_language("en")
    made = Box(tmp_path, monkeypatch)
    monkeypatch.setattr("nexgen_core.secrets_store.opencode_auth.sync_credential_store", lambda payload: None)
    yield made
    made.close()
    i18n.set_language(None)


def strata_key(box: Box, value: str) -> None:
    run = box.tmp / "run-app-1.json"
    document = json.loads(run.read_text(encoding="utf-8"))
    run.write_text(json.dumps({**document, "api_key": value}), encoding="utf-8")


def test_sync_copies_stratas_key_to_this_computer_and_follows_a_change(box: Box, capsys):
    box.declare({**box.strata_row("big", "app-1", "qwen-big"), **ADAPTER})

    lines = engine_cmds._local_key_lines("apply")

    assert deposit_env.read_deposit()["STRATA_API_KEY"] == "never-shown"
    assert "STRATA_API_KEY" in operations.list_names(store_layout.current())["this_host"]
    assert key_files.path_for("STRATA_API_KEY").read_text(encoding="utf-8") == "never-shown"
    assert lines and "never-shown" not in " ".join(lines) + "".join(capsys.readouterr())
    assert engine_cmds._local_key_lines("apply") == []  # unchanged: the store is not written again

    strata_key(box, "invented-second-key")
    engine_cmds._local_key_lines("guard")

    assert deposit_env.read_deposit()["STRATA_API_KEY"] == "invented-second-key"
    assert key_files.path_for("STRATA_API_KEY").read_text(encoding="utf-8") == "invented-second-key"


def test_a_model_without_the_adapter_gets_no_key(box: Box):
    box.declare(box.strata_row("big", "app-1", "qwen-big"))

    assert local_keys.bring() == [] and deposit_env.read_deposit() == {}


def test_the_bots_file_points_at_the_private_key_file_and_holds_no_value(box: Box):
    box.declare({**box.strata_row("big", "app-1", "qwen-big"), **ADAPTER})
    local_keys.bring()

    document = local_chat.lock_document(load_models()[0])

    provider = document["providers"]["nexgen-local-big"]
    assert provider["settings"]["apiKey"] == "{file:" + key_files.path_for("STRATA_API_KEY").as_posix() + "}"
    assert "never-shown" not in json.dumps(document)
    assert box.tmp / "vault" not in key_files.folder().parents


def test_the_doctor_says_when_the_bot_cannot_receive_its_key(box: Box, monkeypatch):
    monkeypatch.setenv("UNSLOTH_API_KEY", "only-in-the-environment")
    box.declare({**box.unsloth_row("open"), **ADAPTER})

    missing = check_local_models()

    assert missing.severity == Severity.WARN and "open (UNSLOTH_API_KEY)" in missing.message
    assert "nexgen secret set UNSLOTH_API_KEY" in missing.action

    operations.set_value(store_layout.current(), "UNSLOTH_API_KEY", "invented-unsloth-key", this_host=True)
    assert check_local_models().severity == Severity.OK  # `secret set` wrote the key file itself

    key_files.path_for("UNSLOTH_API_KEY").unlink()
    behind = check_local_models()
    assert behind.severity == Severity.WARN and "nexgen sync" in behind.action

    operations.remove_value(store_layout.current(), "UNSLOTH_API_KEY")
    assert not key_files.path_for("UNSLOTH_API_KEY").exists()


def test_local_use_takes_the_key_from_the_deposit(box: Box, capsys, monkeypatch):
    monkeypatch.delenv("UNSLOTH_API_KEY")
    box.declare(box.unsloth_row("open"))

    code, payload = box.run(capsys, "use", "open")

    assert (code, payload["error"]) == (1, "key_missing")
    assert "nexgen secret set UNSLOTH_API_KEY" in payload["message"]

    operations.set_value(store_layout.current(), "UNSLOTH_API_KEY", "pretend-key", this_host=True)
    code, payload = box.run(capsys, "use", "open")

    assert (code, payload.get("action")) == (0, "started"), payload
    assert box.run(capsys, "status")[1]["models"][0]["responding"]
    assert box.run(capsys, "stop")[1]["stopped"] == ["open"]
