"""A worker's trace: nothing is touched unless the handle is a worker's and Orca says the work is over."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from nexgen_core import leftover_programs, orphan_helpers, process_table, save_reminders, worker_trace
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
    monkeypatch.setattr(worker_trace, "finish", lambda handle, run: finished.append(handle))
    monkeypatch.setattr(worker_trace, "state_of", lambda handle: ("ready", "released", "run"))
    worker_trace.delivered("structworker_a")
    assert finished == []
    monkeypatch.setattr(worker_trace, "state_of", lambda handle: ("succeeded", "released", "run"))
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
    monkeypatch.setattr(worker_trace, "state_of", lambda handle: ("succeeded", "released", "run"))
    monkeypatch.setattr(worker_trace, "named", lambda handle, run: False)
    worker_trace.delivered("structworker_done")
    assert not mine.exists() and not _running(mine_pid)
    assert other.exists() and _running(other_pid) and _running(person)


def test_a_worker_killed_outright_is_cleared_at_the_next_birth(machine, monkeypatch):
    dead, dead_pid = _worker("structworker_dead", machine, owner=2**22 - 3, owner_started=1.0)
    assert worker_trace.stale() == [str(dead)]
    monkeypatch.setattr(worker_trace, "states", lambda: {"structworker_dead": ("failed", "released", "")})
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)
    monkeypatch.setattr(worker_trace.processes, "lower_priority", lambda pid: True)
    worker_trace.birth("structworker_next")
    worker_trace.sweep_dead("structworker_next")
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


def test_a_delivery_that_points_into_the_folder_keeps_it_for_a_week(machine, monkeypatch):
    folder, _pid = _worker("structworker_report", machine)
    body = json.dumps({"reportPath": str(folder / "report.md")})  # as Orca carries it: JSON inside JSON
    monkeypatch.setattr("nexgen_core.checks.orca_checks._binary", lambda: "orca")
    monkeypatch.setattr(worker_trace, "_call", lambda *a: (True, {"messages": [{"payload": body}]}, ""))
    worker_trace.finish("structworker_report", "run")
    assert folder.exists() and worker_trace.kept(worker_trace.card_of(folder))
    assert "kept until" in (worker_trace.resolve_state_dir() / "worker-trace.log").read_text(encoding="utf-8")


def test_removing_a_folder_leaves_what_its_links_point_to(tmp_path):
    real = tmp_path / "project" / "node_modules"
    real.mkdir(parents=True)
    (real / "kept.js").write_text("x", encoding="utf-8")
    folder = tmp_path / "trace"
    folder.mkdir()
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(real), str(folder / "node_modules"))
    else:
        (folder / "node_modules").symlink_to(real, target_is_directory=True)
    assert worker_trace.remove(folder) and not folder.exists()
    assert (real / "kept.js").read_text(encoding="utf-8") == "x"


def test_a_failure_that_cannot_be_retried_stays_an_os_error():
    refused = PermissionError("no")
    with pytest.raises(PermissionError):
        worker_trace._writable_again(os.open, "anything", refused)
    with pytest.raises(PermissionError):
        worker_trace._writable_again(os.scandir, "anything", (PermissionError, refused, None))


def test_orca_is_asked_once_and_a_long_dead_unlisted_folder_goes(machine, monkeypatch):
    old, _pid = _worker("structworker_old", machine, owner=2**22 - 3, owner_started=1.0)
    recent, _pid = _worker("structworker_recent", machine, owner=2**22 - 3, owner_started=1.0)
    os.utime(old, (1, 1))
    asked: list[int] = []
    monkeypatch.setattr(worker_trace, "states", lambda: asked.append(1) or {})
    worker_trace.sweep_dead("structworker_new")
    assert asked == [1] and not old.exists() and recent.exists()


@pytest.mark.parametrize("line", ["C:/Program Files/GnuPG/bin/gpg-agent.exe --daemon", "/usr/bin/gpg-agent --daemon",
                                  "keyboxd", "scdaemon --multi-server", "dirmngr --daemon", "ssh-agent -s",
                                  "adb -L tcp:5037 fork-server", "python -m nexgen_local gate run --service"])
def test_a_program_the_whole_computer_shares_is_never_closed(line):
    words = tuple(line.split(" --")[0:1]) + tuple(line.split()[1:]) if "Program Files" in line else tuple(line.split())
    entry = process_table.Entry(1, 0, "program", words, 1.0, True)
    assert leftover_programs._protected([entry], {}, (), places=False)


@pytest.mark.parametrize("enabled", ["false", "true"])
def test_switched_off_means_the_hook_starts_nothing(tmp_path, enabled):
    marker = tmp_path / "started"
    script = tmp_path / "program.py"
    script.write_text(f"open({str(marker)!r}, 'w').close()", encoding="utf-8")
    hook = (Path(worker_trace.__file__).parents[2] / "agent-universal-layer/hooks/nexgen-worker.mjs").as_uri()
    windowless = save_reminders._worker_command()[0]  # pythonw, as installed: a detached python.exe can open a window
    config = json.dumps({"cleanup": enabled == "true", "worker": [windowless, str(script)], "workerFolder": "nexgen"})
    subprocess.run([shutil.which("node"), "--input-type=module", "-e",
                    f"import({json.dumps(hook)}).then((m) => m.workerHook({config}, false))"],
                   env={**os.environ, worker_trace.HANDLE: "structworker_switch"}, check=True, timeout=30,
                   **no_window_kwargs())
    assert marker.exists() == (enabled == "true")


def test_workers_cut_off_by_a_restart_are_left_for_orca_to_resume(machine, monkeypatch):
    handles = [f"structworker_restart{n}" for n in range(9)]
    for handle in handles:
        folder = worker_trace.root() / handle
        folder.mkdir(parents=True)
        (folder / worker_trace.CARD).write_text(json.dumps({"owner": 2**22 - 3, "owner_started": 1.0}), encoding="utf-8")
        os.utime(folder, (1, 1))
    monkeypatch.setattr(worker_trace, "states", lambda: {h: ("ready", "released", "run") for h in handles})
    monkeypatch.setattr(worker_trace, "named", lambda handle, run: False)
    worker_trace.sweep_dead("structworker_new")
    assert all((worker_trace.root() / handle).exists() for handle in handles)
