"""Another alignment of this machine holding the host lock is waited out, not answered by going back.

`nexgen sync` and `vault push` wait 30 seconds for the lock and give up; the guard that holds it can run for
minutes. The update treated that as a failure of the release.
"""
from __future__ import annotations

import subprocess

import pytest

from nexgen_core import publisher, updater_exec
from nexgen_core.lock import EXIT_BUSY_MANUAL, host_mutation
from test_nexgen_update_vault_behind import _update, installed  # noqa: F401 - fixture


@pytest.mark.parametrize("busy", ["apply", "vault"])
def test_a_busy_lock_is_waited_out_in_the_same_run(installed, monkeypatch, capsys, busy):  # noqa: F811
    updater, engine, data, _other, _head = installed
    inner, calls = updater._run, []
    monkeypatch.setattr(updater_exec, "LOCK_BUSY_RETRY_SECONDS", (0.0, 0.0), raising=False)

    def run(args, **kwargs):
        if busy in args:
            calls.append(args)
            if len(calls) == 1:
                return subprocess.CompletedProcess(args, EXIT_BUSY_MANUAL, "another sync is still running", "")
        return inner(args, **kwargs)

    monkeypatch.setattr(updater, "_run", run)

    assert _update(updater, engine, data) == 0, capsys.readouterr().err
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.2.0"


def test_vault_push_says_busy_with_its_own_exit_code(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_SYNC_LOCK_FILE", str(tmp_path / "held.lock"))
    with host_mutation("another-cycle"):
        code, said = publisher.Publisher(vault_data=tmp_path).publish(timeout=0)

    assert code == EXIT_BUSY_MANUAL
    assert "held.lock" in said
