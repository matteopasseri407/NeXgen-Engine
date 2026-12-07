"""One update at a time, and a cut-off update is repaired by the next one.

The operating system's lock goes away with its process, so a dead update never blocks the next; a live one
does, and the second run says who holds it instead of waiting in silence. The journal is what lets the run
after a closed terminal or a power cut know that the machine may be half-new.
"""
from __future__ import annotations

import subprocess
import sys
import time

import pytest
from conftest import REAL_VAULT

SCRIPTS = REAL_VAULT / "03-INFRA" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from nexgen_core import updater_lock  # noqa: E402

HOLD = (
    "import os, sys, time\n"
    f"sys.path.insert(0, {str(SCRIPTS)!r})\n"
    "from pathlib import Path\n"
    "from nexgen_core import updater_lock\n"
    "with updater_lock.exclusive(Path(sys.argv[1])):\n"
    "    print('held', os.getpid(), flush=True)\n"
    "    time.sleep(120)\n"
)


def _holder(state: str) -> subprocess.Popen:
    """A live holder. On Windows a venv's python.exe is a launcher, so the pid that counts is the one it prints."""
    proc = subprocess.Popen([sys.executable, "-c", HOLD, state], stdout=subprocess.PIPE, text=True)
    word, pid = proc.stdout.readline().split()
    assert word == "held"
    proc.holder_pid = int(pid)
    return proc


def test_a_second_update_refuses_at_once_and_names_the_one_that_runs(tmp_path):
    holder = _holder(str(tmp_path))
    try:
        started = time.monotonic()
        with pytest.raises(updater_lock.AlreadyRunning) as busy, updater_lock.exclusive(tmp_path):
            pass
        assert time.monotonic() - started < 5, "the second update waited instead of saying who holds the lock"
        assert f"pid {holder.holder_pid}" in str(busy.value)
    finally:
        holder.kill()
        holder.wait()


def test_the_lock_of_a_process_that_died_is_taken_over_and_the_note_it_left_is_reported(tmp_path):
    holder = _holder(str(tmp_path))
    holder.kill()
    holder.wait()

    with updater_lock.exclusive(tmp_path) as left_behind:
        assert left_behind["pid"] == holder.holder_pid, "the note of the dead run was not reported"

    with updater_lock.exclusive(tmp_path) as clean:
        assert clean == {}, "a run that ended cleanly leaves no note behind"


def test_the_journal_is_kept_until_the_machine_is_whole(tmp_path):
    assert updater_lock.read_journal(tmp_path) == {}
    updater_lock.write_journal(tmp_path, previous_head="abc123", target_label="v0.2.0", step="merge")
    updater_lock.mark_step(tmp_path, "apply")
    journal = updater_lock.read_journal(tmp_path)
    assert (journal["previous_head"], journal["target_label"], journal["step"]) == ("abc123", "v0.2.0", "apply")
    updater_lock.clear_journal(tmp_path)
    updater_lock.clear_journal(tmp_path)  # clearing twice is not an error
    assert updater_lock.read_journal(tmp_path) == {}


def _load_updater():
    import importlib.util

    spec = importlib.util.spec_from_file_location("nexgen_update_lock_under_test", SCRIPTS / "nexgen_core" / "updater.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("flags", "code"), [(["--yes"], 75), (["--unattended"], 0)])
def test_an_update_started_over_a_running_one_steps_aside_at_once(tmp_path, capsys, flags, code):
    """The hourly beat that finds a manual update running leaves quietly (0); a person is told, with code 75."""
    from test_nexgen_update_command import _env, _git, _upgrade_fixture

    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()
    holder = _holder(str(engine.parent / "state"))
    try:
        started = time.monotonic()
        result = updater.main([*flags, "--allow-unverified"], environ=_env(engine))
        assert time.monotonic() - started < 30, "the second update waited for the first"
    finally:
        holder.kill()
        holder.wait()

    assert result == code
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before
    assert f"pid {holder.holder_pid}" in capsys.readouterr().err
