"""The credential store: `nexgen secret set | remove | list`, and the file the tools read.

Everything runs in temporary folders with invented values. The machine key, the encrypted store and the runtime file
are the ones the product writes, none of them the owner's; the real `age` program is used where it is installed, and a
small stand-in with the same contract (encrypt for recipients, decrypt only with a listed key) where it is not.
The rule that must never bend: a value is typed at a keyboard, goes into the store and the runtime file, and appears
nowhere else.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import deposit_env, entrypoints, i18n, shims  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import main  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.secrets_store import age_cli, materialize, opencode_auth, operations, store  # noqa: E402 - sys.path shim
from nexgen_core.secrets_store import layout as store_layout  # noqa: E402 - sys.path shim

REAL_AGE = age_cli.available()

VALUE = "sk-test-INVENTED-a1b2c3d4e5"
OTHER = "sk-test-ANOTHER-f6g7h8i9j0"


def _install_stand_in_for_age(monkeypatch) -> None:
    """`age` for machines without it: the contract the store relies on, none of the cryptography."""
    import base64

    def keygen(identity: Path) -> None:
        public = "age1stand" + os.urandom(8).hex()
        identity.write_text(f"# public key: {public}\nAGE-SECRET-KEY-STAND-IN\n", encoding="utf-8")

    def encrypt(data: bytes, recipients: list[str]) -> bytes:
        return ("|".join(recipients) + "\n").encode() + base64.b64encode(data[::-1])

    def decrypt(data: bytes, identity: Path) -> bytes:
        head, _, body = data.partition(b"\n")
        mine = identity.read_text(encoding="utf-8").splitlines()[0].split(":", 1)[1].strip()
        if mine not in head.decode().split("|"):
            raise age_cli.SecretsError("no matching key")
        return base64.b64decode(body)[::-1]

    monkeypatch.setattr(age_cli, "available", lambda: True)
    monkeypatch.setattr(age_cli, "keygen", keygen)
    monkeypatch.setattr(age_cli, "encrypt", encrypt)
    monkeypatch.setattr(age_cli, "decrypt", decrypt)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """A vault, a key folder and a runtime file in tmp_path; OpenCode never reached."""
    monkeypatch.setenv("KNOWLEDGE_VAULT_PATH", str(tmp_path / "vault"))
    monkeypatch.delenv("AGENT_VAULT_DATA", raising=False)
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("NEXGEN_SECRETS_KEY_DIR", str(tmp_path / "keys"))
    monkeypatch.setenv("NEXGEN_SECRETS_ENV", str(tmp_path / "secrets.env"))
    monkeypatch.setenv("NEXGEN_SECRETS_HOST", "test-host")
    monkeypatch.setenv("OPENCODE_AUTH_JSON", str(tmp_path / "auth.json"))
    real_which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "opencode" else real_which(name, *a, **k))
    if not REAL_AGE:
        _install_stand_in_for_age(monkeypatch)
    i18n.set_language("en")
    yield tmp_path
    i18n.set_language(None)


def _layout():
    return store_layout.current()


def test_a_stored_value_is_encrypted_at_rest_and_reaches_the_tools_file(isolated):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    assert VALUE.encode() not in (isolated / "vault" / "99-SECRETS" / "secrets.yaml.age").read_bytes()
    assert deposit_env.read_deposit()["FAKE_API_KEY"] == VALUE
    if os.name != "nt":
        assert (isolated / "secrets.env").stat().st_mode & 0o777 == 0o600


def test_list_gives_names_and_never_a_value(isolated, capsys):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    operations.set_value(_layout(), "FAKE_HOST_KEY", OTHER, this_host=True)
    assert main(["secret", "list", "--json"]) == 0
    out = capsys.readouterr().out
    reply = json.loads(out)
    assert reply["shared"] == ["FAKE_API_KEY"] and reply["this_host"] == ["FAKE_HOST_KEY"]
    assert VALUE not in out and OTHER not in out


def test_remove_drops_the_name_from_the_store_and_from_the_tools_file(isolated, capsys):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    assert main(["secret", "remove", "FAKE_API_KEY", "--json"]) == 0
    assert "FAKE_API_KEY" not in deposit_env.read_deposit()
    assert operations.list_names(_layout())["shared"] == []
    assert VALUE not in capsys.readouterr().out


def test_removing_a_name_that_is_not_stored_says_so_and_changes_nothing(isolated, capsys):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    assert main(["secret", "remove", "NOT_THERE", "--json"]) == 2
    reply = json.loads(capsys.readouterr().out)
    assert reply["ok"] is False and "nexgen secret list" in reply["remedy"]
    assert operations.list_names(_layout())["shared"] == ["FAKE_API_KEY"]


def test_a_rotated_value_is_retired_and_cannot_come_back(isolated):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    assert operations.set_value(_layout(), "FAKE_API_KEY", OTHER)["rotated"] is True
    with pytest.raises(age_cli.SecretsError, match="retired"):
        operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    assert deposit_env.read_deposit()["FAKE_API_KEY"] == OTHER


def test_a_revoked_key_is_refused_if_stored_again_even_under_another_name(isolated):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    operations.remove_value(_layout(), "FAKE_API_KEY", revoked=True)
    with pytest.raises(age_cli.SecretsError, match="retired"):
        operations.set_value(_layout(), "FAKE_OTHER_NAME", VALUE)


def test_a_plain_remove_lets_the_same_value_be_stored_again(isolated):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    operations.remove_value(_layout(), "FAKE_API_KEY")
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    assert deposit_env.read_deposit()["FAKE_API_KEY"] == VALUE


def test_a_vault_only_name_is_stored_but_never_exported(isolated):
    operations.set_value(_layout(), "FAKE_BACKUP__NOENV", VALUE)
    assert "FAKE_BACKUP__NOENV" not in deposit_env.read_deposit()
    assert operations.list_names(_layout())["shared"] == ["FAKE_BACKUP__NOENV"]


def test_a_host_only_value_is_read_back_by_this_host_alone(isolated):
    operations.set_value(_layout(), "FAKE_HOST_KEY", VALUE, this_host=True)
    payload = store.load(_layout())
    assert payload["per_host"]["test-host"]["FAKE_HOST_KEY"] != VALUE
    assert "FAKE_HOST_KEY" not in payload.get("shared", {})
    assert deposit_env.read_deposit()["FAKE_HOST_KEY"] == VALUE


def test_secret_remove_can_preview_and_remove_a_named_other_host(isolated, capsys):
    operations.set_value(_layout(), "OCR_TUNNEL_PORT", VALUE, this_host=True)
    payload = store.load(_layout())
    payload["per_host"]["vps"] = payload["per_host"].pop("test-host")
    store.save(_layout(), payload)
    assert main(["secret", "remove", "OCR_TUNNEL_PORT", "--host", "vps", "--dry-run", "--json"]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["changed"] is False and preview["host"] == "vps"
    assert "OCR_TUNNEL_PORT" in store.load(_layout())["per_host"]["vps"]
    assert main(["secret", "remove", "OCR_TUNNEL_PORT", "--host", "vps", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["changed"] is True and result["host"] == "vps"
    assert "OCR_TUNNEL_PORT" not in store.load(_layout())["per_host"].get("vps", {})
    assert "OCR_TUNNEL_PORT" not in deposit_env.read_deposit()


def test_create_only_refuses_a_name_that_exists(isolated):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    with pytest.raises(age_cli.SecretsError, match="already stored"):
        operations.set_value(_layout(), "FAKE_API_KEY", OTHER, create_only=True)
    assert deposit_env.read_deposit()["FAKE_API_KEY"] == VALUE


@pytest.mark.parametrize("bad", ["", "1ABC", "A B", "A=B", "A;rm", "../x"])
def test_a_name_that_is_not_a_variable_name_is_refused(isolated, bad):
    with pytest.raises(age_cli.SecretsError):
        operations.set_value(_layout(), bad, VALUE)


def test_a_value_with_quotes_survives_the_runtime_file(isolated):
    tricky = "it's \"quoted\" $HOME `x`"
    operations.set_value(_layout(), "FAKE_API_KEY", tricky)
    assert deposit_env.read_deposit()["FAKE_API_KEY"] == tricky


def test_set_without_a_keyboard_stores_nothing_and_says_where_the_value_is_typed(isolated, capsys, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert main(["secret", "set", "FAKE_API_KEY", "--json"]) == 3
    reply = json.loads(capsys.readouterr().out)
    assert reply["ok"] is False
    assert "keyboard" in reply["error"] and "nexgen secret set FAKE_API_KEY" in reply["remedy"]
    assert not (isolated / "vault" / "99-SECRETS").exists()
    assert not (isolated / "keys").exists()


def test_set_never_takes_a_value_from_a_pipe(isolated, capsys, monkeypatch):
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(VALUE + "\n"))
    assert main(["secret", "set", "FAKE_API_KEY"]) == 3
    assert VALUE not in capsys.readouterr().out
    assert not (isolated / "secrets.env").exists()


def test_set_at_a_keyboard_asks_hidden_and_prints_no_value(isolated, capsys, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    asked = []
    monkeypatch.setattr("getpass.getpass", lambda prompt="": asked.append(prompt) or VALUE)
    assert main(["secret", "set", "FAKE_API_KEY", "--json"]) == 0
    captured = capsys.readouterr()
    assert VALUE not in captured.out + captured.err and asked and VALUE not in asked[0]
    assert json.loads(captured.out)["name"] == "FAKE_API_KEY"
    assert deposit_env.read_deposit()["FAKE_API_KEY"] == VALUE


def test_dry_run_changes_nothing_and_does_not_ask(isolated, capsys, monkeypatch):
    monkeypatch.setattr("getpass.getpass", lambda prompt="": pytest.fail("a dry run must not ask for a value"))
    assert main(["secret", "set", "FAKE_API_KEY", "--dry-run", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["changed"] is False
    assert not (isolated / "vault").exists() and not (isolated / "keys").exists()
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    assert main(["secret", "remove", "FAKE_API_KEY", "--dry-run", "--json"]) == 0
    assert operations.list_names(_layout())["shared"] == ["FAKE_API_KEY"]


def test_the_old_name_is_an_alias_of_the_new_command():
    assert shims.LEGACY_ALIASES["nexgen-secrets"] == ["secrets-legacy"]
    assert callable(entrypoints.nexgen_secrets)


def test_the_status_message_names_the_real_command(isolated, capsys):
    from nexgen_core.cli import secret_cmds

    assert "nexgen secret set <NAME>" in i18n.t("At this machine's keyboard, run: nexgen secret set <NAME>")
    assert "nexgen-secrets" not in Path(secret_cmds.__file__).read_text(encoding="utf-8")


def test_provider_keys_follow_the_names_the_doctor_compares(isolated):
    payload = {"shared": {"DEEPSEEK_API_KEY": VALUE, "OPENCODE_GO_API_KEY": OTHER}}
    keys = opencode_auth.provider_keys(payload)
    assert keys == {"deepseek": VALUE, "opencode-go": OTHER, "opencode": OTHER}
    retired = {"shared": {"DEEPSEEK_API_KEY": VALUE}, "retired": [{"sha256": store.fingerprint(VALUE)}]}
    assert opencode_auth.provider_keys(retired) == {}


def test_auth_json_is_aligned_and_other_entries_are_kept(isolated):
    path = isolated / "auth.json"
    path.write_text(json.dumps({"oauth-thing": {"type": "oauth"}, "deepseek": {"type": "api", "key": OTHER}}), encoding="utf-8")
    operations.set_value(_layout(), "DEEPSEEK_API_KEY", VALUE)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["deepseek"]["key"] == VALUE and data["oauth-thing"] == {"type": "oauth"}


def test_the_plan_for_opencodes_own_store_removes_the_stale_and_imports_the_missing():
    creds = [{"id": "c1", "integrationID": "deepseek", "value": {"type": "key", "key": "old-key"}},
             {"id": "c2", "integrationID": "other", "value": {"type": "key", "key": OTHER}}]
    remove, imports = opencode_auth.plan(creds, {"deepseek": VALUE}, {store.fingerprint(OTHER)})
    assert remove == [("deepseek", "c1"), ("other", "c2")] or sorted(remove) == [("deepseek", "c1"), ("other", "c2")]
    assert [i["integrationID"] for i in imports] == ["deepseek"] and imports[0]["id"] == "c1"


def test_a_missing_age_program_is_a_message_with_the_install_hint(isolated, monkeypatch, capsys):
    monkeypatch.setattr(age_cli, "available", lambda: False)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("getpass.getpass", lambda prompt="": VALUE)
    assert main(["secret", "set", "FAKE_API_KEY", "--json"]) == 2
    reply = json.loads(capsys.readouterr().out)
    assert "age" in reply["error"] and "winget install" in reply["remedy"]


def test_a_store_this_machine_cannot_open_is_reported_with_the_way_in(isolated, capsys):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    shutil.rmtree(isolated / "keys")
    assert main(["secret", "list", "--json"]) == 2
    assert "vault push" in json.loads(capsys.readouterr().out)["remedy"]


def test_the_runtime_file_lines_are_what_the_deposit_reader_expects(isolated):
    payload = {"shared": {"B_KEY": "b", "A_KEY": "a x"}}
    assert materialize.lines(payload, _layout()) == ["export A_KEY='a x'", "export B_KEY=b"]
