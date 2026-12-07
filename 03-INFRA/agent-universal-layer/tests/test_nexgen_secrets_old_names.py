"""The old subcommand names, where the engine's manager can answer them cheaply and honestly.

`set-host` and `rename` work; `doctor` points to the commands that replaced it; `get` and `set-oauth` say why they
are not here and fail, so a script that depended on them stops loudly instead of reading an empty value.
Fake deposits in a temporary folder, invented values.
"""
# ruff: noqa: F811 - `isolated` is the fixture of test_nexgen_secrets_store, imported and then named as an argument
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from test_nexgen_secrets_store import OTHER, VALUE, isolated  # noqa: E402, F401 - the fake home and the invented values

from nexgen_core import deposit_env  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import main  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.secrets_store import layout as store_layout  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.secrets_store import operations, store  # noqa: E402 - sys.path shim for cloned checkout


def _layout():
    return store_layout.current()


def test_set_host_is_set_this_host(isolated, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("getpass.getpass", lambda prompt="": VALUE)
    assert main(["secret", "set-host", "FAKE_HOST_KEY"]) == 0
    assert operations.list_names(_layout()) == {"shared": [], "this_host": ["FAKE_HOST_KEY"], "machines": 1}
    assert deposit_env.read_deposit()["FAKE_HOST_KEY"] == VALUE


def test_the_old_names_are_not_advertised_in_the_help(isolated, capsys):
    with pytest.raises(SystemExit):
        main(["secret", "--help"])
    out = capsys.readouterr().out
    assert all(word not in out for word in ("set-host", "rename", "set-oauth"))


def test_rename_moves_a_shared_value_and_leaves_no_trace_of_the_old_name(isolated, capsys):
    operations.set_value(_layout(), "FAKE_OLD_KEY", VALUE)
    assert main(["secret", "rename", "FAKE_OLD_KEY", "FAKE_NEW_KEY", "--json"]) == 0
    reply = json.loads(capsys.readouterr().out)
    assert reply["ok"] is True and reply["changed"] is True and reply["moved"] == ["shared"]
    assert operations.list_names(_layout())["shared"] == ["FAKE_NEW_KEY"]
    deposit = deposit_env.read_deposit()
    assert deposit["FAKE_NEW_KEY"] == VALUE and "FAKE_OLD_KEY" not in deposit


def test_rename_moves_a_this_machine_value_too(isolated):
    operations.set_value(_layout(), "FAKE_OLD_KEY", VALUE, this_host=True)
    operations.rename_value(_layout(), "FAKE_OLD_KEY", "FAKE_NEW_KEY")
    assert operations.list_names(_layout())["this_host"] == ["FAKE_NEW_KEY"]
    assert deposit_env.read_deposit()["FAKE_NEW_KEY"] == VALUE


def test_rename_dry_run_changes_nothing(isolated, capsys):
    operations.set_value(_layout(), "FAKE_OLD_KEY", VALUE)
    before = _layout().store.read_bytes()
    assert main(["secret", "rename", "FAKE_OLD_KEY", "FAKE_NEW_KEY", "--dry-run", "--json"]) == 0
    reply = json.loads(capsys.readouterr().out)
    assert reply["dry_run"] is True and reply["changed"] is False and reply["moved"] == ["shared"]
    assert _layout().store.read_bytes() == before
    assert "FAKE_OLD_KEY" in deposit_env.read_deposit()


def test_rename_refuses_a_name_that_is_taken_and_one_that_is_missing(isolated, capsys):
    operations.set_value(_layout(), "FAKE_OLD_KEY", VALUE)
    operations.set_value(_layout(), "FAKE_TAKEN_KEY", OTHER)
    assert main(["secret", "rename", "FAKE_OLD_KEY", "FAKE_TAKEN_KEY", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["secret", "rename", "NOT_THERE", "FAKE_NEW_KEY", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert operations.list_names(_layout())["shared"] == ["FAKE_OLD_KEY", "FAKE_TAKEN_KEY"]
    assert deposit_env.read_deposit()["FAKE_TAKEN_KEY"] == OTHER


def test_rename_keeps_a_value_that_was_retired_retired(isolated):
    operations.set_value(_layout(), "FAKE_OLD_KEY", VALUE)
    operations.set_value(_layout(), "FAKE_OLD_KEY", OTHER)  # VALUE is retired by the rotation
    operations.rename_value(_layout(), "FAKE_OLD_KEY", "FAKE_NEW_KEY")
    assert store.fingerprint(VALUE) in store.retired_fingerprints(store.load(_layout()))


def test_the_old_doctor_points_to_the_commands_that_replaced_it(isolated, monkeypatch, capsys):
    import nexgen_core.cli as cli

    real, calls = cli.main, []

    def fake(argv):
        if argv and argv[0] in ("doctor",) or argv[:2] == ["secret", "status"]:
            calls.append(list(argv))
            return 3 if argv[0] == "doctor" else 0
        return real(argv)

    monkeypatch.setattr(cli, "main", fake)
    from nexgen_core.cli import secret_legacy_cmds

    assert secret_legacy_cmds.run_old_doctor(["--fix"]) == 3
    assert calls == [["doctor", "--fix"], ["secret", "status"]]
    out = capsys.readouterr().out
    assert "nexgen doctor" in out and "nexgen secret status" in out


@pytest.mark.parametrize("old, words", [("get", ("environment",)), ("set-oauth", ("adapter",))])
def test_get_and_set_oauth_refuse_and_say_why(isolated, capsys, old, words):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    assert main(["secret", old, "FAKE_API_KEY"]) != 0
    out = capsys.readouterr().out
    assert all(word in out for word in words)
    assert VALUE not in out


def test_get_refuses_in_json_with_a_remedy_and_never_a_value(isolated, capsys):
    operations.set_value(_layout(), "FAKE_API_KEY", VALUE)
    assert main(["secret", "get", "FAKE_API_KEY", "--json"]) == 2
    out = capsys.readouterr().out
    reply = json.loads(out)
    assert reply["ok"] is False and "environment" in reply["remedy"] and VALUE not in out


# --- a deposit written by the manager the Vault used to carry ------------------------------------------------------


def _write_deposit_the_old_way(isolated_dir: Path) -> None:
    """The file the old manager wrote, built from its format and not from this engine's writer.

    JSON of {shared, per_host: {host: {NAME: base64(age for that machine)}}, retired: [{name, sha256, ...}],
    recipients}, encrypted with age for every enrolled key, under the machine key the old tool made
    (`identity.agekey` + `identity.agepub`) and the recipient file `<host>.pub`.
    """
    import base64
    import hashlib

    from nexgen_core.secrets_store import age_cli

    layout = _layout()
    layout.key_dir.mkdir(parents=True, exist_ok=True)
    age_cli.keygen(layout.identity)
    public = next(line.split(":", 1)[1].strip() for line in layout.identity.read_text(encoding="utf-8").splitlines()
                  if line.startswith("# public key:"))
    layout.public_key.write_text(public + "\n", encoding="utf-8")
    layout.recipients_dir.mkdir(parents=True, exist_ok=True)
    (layout.recipients_dir / f"{layout.host}.pub").write_text(public + "\n", encoding="utf-8")
    payload = {
        "shared": {"FAKE_API_KEY": VALUE, "FAKE_BACKUP__NOENV": OTHER},
        "per_host": {layout.host: {"FAKE_HOST_KEY": base64.b64encode(age_cli.encrypt(OTHER.encode(), [public])).decode()}},
        "retired": [{"name": "FAKE_OLD_KEY", "sha256": hashlib.sha256(b"sk-test-DEAD-0000").hexdigest(),
                     "retired_at": "2026-01-01", "reason": "rotated"}],
        "recipients": [public],
    }
    layout.store.parent.mkdir(parents=True, exist_ok=True)
    layout.store.write_bytes(age_cli.encrypt(json.dumps(payload).encode("utf-8"), [public]))


def test_a_deposit_written_by_the_old_manager_is_read_with_no_conversion(isolated, capsys):
    from nexgen_core.secrets_store import materialize

    _write_deposit_the_old_way(isolated)
    assert main(["secret", "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["shared"] == ["FAKE_API_KEY", "FAKE_BACKUP__NOENV"] and listed["this_host"] == ["FAKE_HOST_KEY"]
    materialize.write(store.load(_layout()), _layout())
    deposit = deposit_env.read_deposit()
    assert deposit["FAKE_API_KEY"] == VALUE and deposit["FAKE_HOST_KEY"] == OTHER
    assert "FAKE_BACKUP__NOENV" not in deposit


def test_the_old_managers_retired_value_is_still_refused(isolated):
    from nexgen_core.secrets_store.age_cli import SecretsError

    _write_deposit_the_old_way(isolated)
    with pytest.raises(SecretsError, match="retired"):
        operations.set_value(_layout(), "FAKE_NEW_KEY", "sk-test-DEAD-0000")


def test_a_write_by_the_engine_keeps_what_the_old_manager_stored(isolated):
    _write_deposit_the_old_way(isolated)
    operations.set_value(_layout(), "FAKE_NEW_KEY", "sk-test-FRESH-1111")
    payload = store.load(_layout())
    assert {"shared", "per_host", "retired", "recipients"} <= set(payload)
    assert payload["shared"]["FAKE_API_KEY"] == VALUE and len(payload["retired"]) == 1
    assert store.open_host_slot(payload["per_host"][_layout().host]["FAKE_HOST_KEY"], _layout()) == OTHER
