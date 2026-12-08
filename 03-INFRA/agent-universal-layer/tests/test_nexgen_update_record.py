"""Every attempt leaves a record, and an update that goes back says why in one short line.

Nothing of a failed update stayed on disk, so a person who saw it go back once, and succeed the second time, had
nothing to show. Fake engine, fake Vault and bare remote under `tmp_path`.
"""
from __future__ import annotations

import json
import subprocess

import pytest

from nexgen_core import i18n, updater_record
from test_nexgen_update_command import _git
from test_nexgen_update_vault_behind import _update, installed  # noqa: F401 - fixture


def _fail_sync(updater, monkeypatch, said: str) -> None:
    inner = updater._run
    monkeypatch.setattr(updater, "_run", lambda args, **kwargs: (
        subprocess.CompletedProcess(args, 1, said, "") if args[-1] == "apply" else inner(args, **kwargs)
    ))


def _records(engine) -> list[dict]:
    folder = engine.parent / "state" / updater_record.FOLDER
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))]


@pytest.mark.parametrize("language, opening", [("en", "Rolled back to v0.1.0:"), ("it", "Tornato a v0.1.0:")])
def test_going_back_says_the_reason_and_the_next_step_in_one_line(installed, monkeypatch, capsys, language, opening):  # noqa: F811
    updater, engine, data, _other, _head = installed
    monkeypatch.setenv("NEXGEN_LANG", language)
    monkeypatch.setattr(i18n, "_language", None)  # read once per process: this test asks in each of the two
    _fail_sync(updater, monkeypatch, "  ok Skills\n  x [ERROR] the manifest lacks a signature\nAlignment failed\n")

    assert _update(updater, engine, data) == 1
    line = next(line for line in capsys.readouterr().err.splitlines() if line.startswith(opening))
    assert "the manifest lacks a signature" in line and "nexgen update" in line
    assert len(line) < 300
    record = _records(engine)[-1]
    assert (record["outcome"], record["step"], record["to"]) == ("rolled_back", "apply", "v0.2.0")
    assert "the manifest lacks a signature" in record["cause"]


def test_a_good_update_is_recorded_and_only_the_last_five_are_kept(installed):  # noqa: F811
    updater, engine, data, _other, _head = installed
    state = engine.parent / "state"
    for number in range(7):
        updater_record.write(state, {"outcome": "stopped", "to": f"v{number}"})

    assert _update(updater, engine, data) == 0
    records = _records(engine)
    assert len(records) == updater_record.KEEP
    assert records[-1]["outcome"] == "updated"
    assert _git(data, "status", "--porcelain").stdout == ""


def test_a_look_leaves_no_record(installed):  # noqa: F811
    updater, engine, data, _other, _head = installed
    from test_nexgen_update_command import _env

    assert updater.main(["--check"], environ=_env(engine, data)) == 0
    assert _records(engine) == []


def test_a_record_never_carries_a_credential(tmp_path):
    secret = "ghp_" + "a1B2" * 9
    updater_record.write(tmp_path, {"outcome": "rolled_back", "detail": f"fatal: https://x:{secret}@example.com/r.git"})

    assert secret not in json.dumps(updater_record.latest(tmp_path))
