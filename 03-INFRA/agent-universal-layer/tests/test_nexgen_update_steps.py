"""Every step of an update has a name, a line before it and a time limit.

A bot relays what an update prints to a phone. A step that says nothing for ten minutes looks the same as a
step that is stuck, so the update says where it is, and a step that runs out of time stops the update, names
the step and goes back to the version that worked.
"""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import time

from conftest import REAL_VAULT
from test_nexgen_update_command import _env, _git, _upgrade_fixture

SCRIPT = REAL_VAULT / "03-INFRA" / "scripts" / "nexgen_core" / "updater.py"
ENTRY = "03-INFRA/scripts/nexgen_core/cli/__init__.py"

#: A release whose `apply` sleeps: the machine-wide step that, on a real machine, waits for the network.
SLOW_APPLY_ENTRY = (
    "import sys, time\n"
    "verbs = sys.argv[1:]\n"
    "if verbs[:2] == ['doctor', '--summary']:\n"
    "    print('FAIL=0 OK=1 WARN=0 UNDETERMINED=0')\n"
    "elif verbs[:1] == ['apply']:\n"
    "    time.sleep(60)\n"
    "else:\n"
    "    sys.exit(2)\n"
)


def _load_updater():
    spec = importlib.util.spec_from_file_location("nexgen_update_steps_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _publish_slow_apply(origin) -> None:
    """Replace the 0.2.0 release by one whose apply sleeps; the 0.1.0 tree a rollback restores stays honest."""
    (origin / ENTRY).write_text(SLOW_APPLY_ENTRY, encoding="utf-8")
    _git(origin, "commit", "-am", "release v0.2.0 with a slow apply")
    _git(origin, "tag", "-f", "v0.2.0")


def test_every_step_announces_itself_in_order_before_it_runs(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)

    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 0

    lines = [line for line in capsys.readouterr().out.splitlines() if re.match(r"^\d/\d \S", line)]
    assert [line.split()[0] for line in lines] == ["1/6", "2/6", "3/6", "4/6", "5/6", "6/6"]
    assert all(line.endswith("...") for line in lines)


def test_a_step_that_runs_out_of_time_stops_names_itself_and_goes_back(tmp_path, capsys):
    updater = _load_updater()
    origin, engine = _upgrade_fixture(tmp_path)
    _publish_slow_apply(origin)
    environ = {**_env(engine), "NEXGEN_UPDATE_TIMEOUT_SCALE": "0.03"}  # apply: 600s -> 18s, the quick steps keep 3.6s
    started = time.monotonic()

    result = updater.main(["--yes", "--allow-unverified"], environ=environ)

    assert result == 1
    assert time.monotonic() - started < 50, "the update waited for a step past its limit"
    assert (engine / "VERSION").read_text(encoding="utf-8").strip() == "0.1.0", "the machine did not go back"
    error = capsys.readouterr().err
    assert "timeout after 18s" in error
    assert "Rolled back to v0.1.0" in error


def test_the_limits_come_from_one_table_and_one_variable():
    from nexgen_core import updater_steps

    assert updater_steps.limit_for("apply", {}) == 600.0
    assert updater_steps.limit_for("apply", {"NEXGEN_UPDATE_TIMEOUT_SCALE": "3"}) == 1800.0
    assert updater_steps.limit_for("apply", {"NEXGEN_UPDATE_TIMEOUT_SCALE": "banana"}) == 600.0
    assert updater_steps.limit_for("apply", {"NEXGEN_UPDATE_TIMEOUT_SCALE": "-2"}) == 600.0
    assert updater_steps.limit_for("not-a-step", {}) == 120.0


def test_progress_reaches_a_reader_while_the_step_is_still_running(tmp_path):
    """A pipe is block-buffered: without a flush the bot sees nothing until the whole update ends."""
    origin, engine = _upgrade_fixture(tmp_path)
    _publish_slow_apply(origin)
    proc = subprocess.Popen(
        [sys.executable, str(SCRIPT), "--yes", "--allow-unverified"],
        env=_env(engine), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8",
    )
    try:
        deadline = time.monotonic() + 45
        seen = ""
        while time.monotonic() < deadline and not seen.startswith("4/6"):
            seen = proc.stdout.readline()
            if not seen:
                break
        assert seen.startswith("4/6"), f"no progress line arrived before the slow step ended: {seen!r}"
        assert proc.poll() is None, "the line only arrived when the update was over"
    finally:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True) if os.name == "nt" else proc.kill()
        proc.wait()
