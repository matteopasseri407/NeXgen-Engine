"""A worker's trace: nothing is touched unless the handle is a worker's and Orca says the work is over."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from nexgen_core import orphan_helpers, process_table, worker_trace
from nexgen_core.processes import no_window_kwargs


def test_a_session_that_is_not_a_worker_does_nothing(monkeypatch):
    called = []
    monkeypatch.setattr(worker_trace, "delivered", called.append)
    monkeypatch.setattr(worker_trace, "birth", called.append)
    assert worker_trace.main(["x", "delivered", "term_abc"]) == 0
    assert worker_trace.main(["x", "birth", "structworker_../x"]) == 0
    assert called == []


def test_a_finished_turn_is_not_a_delivery(monkeypatch):
    finished = []
    monkeypatch.setattr(worker_trace, "finish", finished.append)
    monkeypatch.setattr(worker_trace, "state_of", lambda handle: ("ready", "released"))
    worker_trace.delivered("structworker_a")
    assert finished == []
    monkeypatch.setattr(worker_trace, "state_of", lambda handle: ("succeeded", "released"))
    worker_trace.delivered("structworker_a")
    assert finished == ["structworker_a"]


#: A program that starts another and ends: what stays behind has no parent, like a server left running.
_LEAVE_RUNNING = ("import subprocess,sys\nfrom nexgen_core.processes import no_window_kwargs\n"
                  "p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'],stdout=subprocess.DEVNULL,"
                  "stderr=subprocess.DEVNULL,**no_window_kwargs())\nprint(p.pid)")


def _left_running(handle: str) -> int:
    env = {**os.environ, "PYTHONPATH": str(Path(worker_trace.__file__).parents[1])}
    if handle:
        env[worker_trace.HANDLE] = handle
    out = subprocess.run([sys.executable, "-c", _LEAVE_RUNNING], env=env, capture_output=True, text=True,
                         check=True, timeout=30, **no_window_kwargs())
    return int(out.stdout)


def _running(pid: int) -> bool:
    return any(entry.pid == pid for entry in process_table.running())


@pytest.fixture
def machine(monkeypatch, tmp_path):
    """Real processes and real folders; the log and `nexgen/` stay inside the test's own folder."""
    monkeypatch.setattr(worker_trace, "root", lambda: tmp_path / "nexgen")
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    started: list[int] = []
    yield started
    for pid in started:
        if _running(pid):
            orphan_helpers.signal_process(pid, True)


def _worker(handle: str, started: list[int], **card) -> tuple[Path, int]:
    folder = worker_trace.root() / handle
    folder.mkdir(parents=True)
    for number in range(1000):
        (folder / f"{number}.tmp").write_text("x", encoding="utf-8")
    (folder / worker_trace.CARD).write_text(json.dumps({"born": 0, **card}), encoding="utf-8")
    started.append(_left_running(handle))
    return folder, started[-1]


def test_delivery_takes_the_workers_programs_and_folder_and_nothing_else(machine, monkeypatch):
    mine, mine_pid = _worker("structworker_done", machine)
    other, other_pid = _worker("structworker_busy", machine)
    person = _left_running("")
    machine.append(person)
    monkeypatch.setattr(worker_trace, "state_of", lambda handle: ("succeeded", "released"))
    worker_trace.delivered("structworker_done")
    assert not mine.exists() and not _running(mine_pid)
    assert other.exists() and _running(other_pid) and _running(person)


def test_a_worker_killed_outright_is_cleared_at_the_next_birth(machine, monkeypatch):
    dead, dead_pid = _worker("structworker_dead", machine, owner=2**22 - 3, owner_started=1.0)
    assert worker_trace.stale() == [str(dead)]
    monkeypatch.setattr(worker_trace, "state_of", lambda handle: ("failed", "released"))
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)
    monkeypatch.setattr(worker_trace.processes, "lower_priority", lambda pid: True)
    worker_trace.birth("structworker_next")
    assert not dead.exists() and not _running(dead_pid)
    assert worker_trace.stale() == []


def test_a_folder_with_a_date_stays_and_is_named_once_the_date_has_passed(machine):
    held, _pid = _worker("structworker_held", machine, until="2999-01-01")
    worker_trace.finish("structworker_held")
    assert held.exists()
    (held / worker_trace.CARD).write_text(json.dumps({"until": "2000-01-01"}), encoding="utf-8")
    assert worker_trace.stale() == [str(held)]


def test_a_folder_that_cannot_be_removed_is_reported(machine, monkeypatch):
    def held_open(*_args, **_kwargs):
        raise PermissionError("in use")

    monkeypatch.setattr(worker_trace.shutil, "rmtree", held_open)
    monkeypatch.setattr(worker_trace.time, "sleep", lambda seconds: None)
    assert worker_trace.remove(Path("anything")) is False
