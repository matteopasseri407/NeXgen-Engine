"""Only a few heavy test runs at once on one computer; the seats never stop a run for good.

Every seat folder here is under the test's own temporary directory.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from nexgen_core import heavy_slots
from nexgen_core.processes import no_window_kwargs

TESTS = Path(__file__).resolve().parent
ENGINE_ROOT = TESTS.parents[2]


def _take(directory, said, env, **kwargs):
    return heavy_slots.take_slot(directory, said.append, env, poll=0.05, **kwargs)


def test_a_second_run_waits_says_so_once_and_enters_when_the_seat_is_free(tmp_path):
    env_a, env_b, said = {"NEXGEN_TEST_SLOTS": "1"}, {"NEXGEN_TEST_SLOTS": "1"}, []
    first = _take(tmp_path, said, env_a)
    assert first is not None and env_a[heavy_slots.HELD_VAR] == "1" and said == []

    def hear(line: str) -> None:
        said.append(line)
        first.release()  # the first run ends while the second one is waiting

    second = heavy_slots.take_slot(tmp_path, hear, env_b, poll=0.05, max_wait=30)

    assert second is not None
    assert len(said) == 1 and said[0].startswith("waiting for a test slot")
    heavy_slots.release_slot(second, env_b)
    assert heavy_slots.HELD_VAR not in env_b


def test_two_seats_by_default_and_the_third_gives_up_only_after_the_wait(tmp_path):
    said = []
    one, two = _take(tmp_path, said, {}), _take(tmp_path, said, {})
    assert one is not None and two is not None and said == []

    assert _take(tmp_path, said, {}, max_wait=0.2) is None
    assert "running without one" in said[-1]
    one.release()
    two.release()


def test_a_run_started_by_a_run_that_holds_a_seat_does_not_wait(tmp_path):
    held = _take(tmp_path, [], {"NEXGEN_TEST_SLOTS": "1"})
    said = []

    assert _take(tmp_path, said, {"NEXGEN_TEST_SLOTS": "1", heavy_slots.HELD_VAR: "1"}) is None
    assert said == []
    held.release()


def test_seats_that_cannot_be_created_never_block(tmp_path):
    blocker = tmp_path / "a-file"
    blocker.write_text("", encoding="utf-8")
    said = []

    assert _take(blocker / "slots", said, {}) is None
    assert len(said) == 1 and "running without one" in said[0]


@pytest.mark.parametrize("env,count", [
    ({}, 2), ({"CI": "true"}, 0), ({"CI": "true", "NEXGEN_TEST_SLOTS": "3"}, 3),
    ({"NEXGEN_TEST_SLOTS": "0"}, 0), ({"NEXGEN_TEST_SLOTS": "many"}, 2),
])
def test_how_many_seats(env, count):
    assert heavy_slots.slot_count(env) == count


def test_a_pytest_typed_by_hand_waits_for_a_seat_and_says_it(tmp_path):
    """The real `conftest.py`, started the way a person starts it, with this computer's only seat taken."""
    state = tmp_path / "state"
    held = heavy_slots.take_slot(state / heavy_slots.FOLDER, print, {"NEXGEN_TEST_SLOTS": "1"})
    env = {k: v for k, v in os.environ.items() if k not in ("CI", heavy_slots.HELD_VAR, "PYTEST_ADDOPTS")}
    env.update(AGENT_STATE_DIR=str(state), NEXGEN_TEST_SLOTS="1", PYTHONUNBUFFERED="1")
    child = subprocess.Popen(
        [sys.executable, "-m", "pytest", str(Path(__file__)), "-k", "matches_no_test_at_all",
         "-p", "no:cacheprovider"],
        cwd=ENGINE_ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **no_window_kwargs())
    watchdog = threading.Timer(120, child.kill)
    watchdog.start()
    try:
        seen = []
        for line in child.stdout:
            seen.append(line)
            if "waiting for a test slot" in line:
                break
        assert child.poll() is None, "".join(seen)
        held.release()
        rest = child.communicate(timeout=120)[0]
    finally:
        watchdog.cancel()
        child.kill()
    assert child.returncode == 5, "".join(seen) + rest  # 5: pytest ran and selected no test
