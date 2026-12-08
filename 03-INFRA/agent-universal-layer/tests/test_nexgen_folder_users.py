"""Which processes use a folder, read from pretend ones and from this test process itself.

Nothing is started and nothing is signalled. Linux's `/proc` is a pretend tree; the
only real process read for its paths is the one running the test.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from nexgen_core import folder_users
from nexgen_core.folder_users import Process


def _pids(folder: Path, processes: list[Process]) -> list[int]:
    return [p.pid for p in folder_users.using(folder, processes)]


def test_a_path_inside_the_folder_counts_and_a_neighbour_with_the_same_start_does_not(tmp_path):
    folder = tmp_path / "ws"
    processes = [
        Process(1, "a", (str(folder),)),
        Process(2, "b", ("/somewhere/else", str(folder / ".venv" / "bin" / "python"))),
        Process(3, "c", (str(tmp_path / "ws-2" / "x"),)),
        Process(4, "d", (str(tmp_path),)),
    ]

    assert _pids(folder, processes) == [1, 2]


def test_the_linux_reader_sees_the_program_the_script_the_cwd_and_an_activated_environment(tmp_path):
    proc, ws = tmp_path / "proc", tmp_path / "ws"
    links: dict[str, str] = {}

    def add(pid: int, argv: list[str], *, cwd: str = "/home/x", exe: str = "/usr/bin/python3", environ: str = "") -> None:
        entry = proc / str(pid)
        entry.mkdir(parents=True)
        (entry / "cmdline").write_bytes("\0".join(argv).encode() + b"\0")
        (entry / "environ").write_bytes(f"HOME=/home/x\0{environ}".encode())
        links[str(entry / "cwd")] = cwd
        links[str(entry / "exe")] = exe

    # The program of a venv python is a link out of it: only its first argument names the folder.
    add(10, [str(ws / ".venv" / "bin" / "python"), "-m", "http.server"])
    add(11, ["bash"], cwd=str(ws / "sub"), exe="/usr/bin/bash")
    add(12, ["python3", str(ws / "tool.py")])
    add(13, ["python", "-c", "pass"], environ=f"VIRTUAL_ENV={ws / '.venv'}\0")
    add(14, ["python3", "./run.py"], cwd=str(ws))
    add(15, ["vim", "-R", str(ws / "notes")])  # a file merely named later in the command line keeps nothing
    add(16, ["sleep", "5"], exe="/usr/bin/sleep")
    (proc / "self").mkdir()

    def readlink(path: str) -> str:
        if path not in links:
            raise PermissionError(path)
        return links[path]

    found = folder_users.linux_processes(proc, readlink)

    assert sorted(_pids(ws, found)) == [10, 11, 12, 13, 14]
    assert {p.name for p in found if p.pid in (10, 11)} == {"python", "bash"}


def test_a_missing_proc_is_unreadable_not_empty(tmp_path):
    with pytest.raises(folder_users.Unreadable):
        folder_users.linux_processes(tmp_path / "nowhere")


@pytest.mark.skipif(not (os.name == "nt" or os.path.isdir("/proc/self")), reason="no process list on this system")
def test_this_computer_reads_back_this_process_its_program_and_its_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    found = folder_users.running()

    assert os.getpid() in _pids(tmp_path, found)
    own = next(p for p in found if p.pid == os.getpid())
    assert any(Path(path).name.lower().startswith("python") for path in own.paths), (sys.executable, own.paths)


def test_a_reader_that_cannot_find_this_process_is_not_trusted(monkeypatch):
    monkeypatch.setattr(folder_users, "windows_processes", lambda: [Process(1, "a", ("x",))])
    monkeypatch.setattr(folder_users, "linux_processes", lambda: [Process(1, "a", ("x",))])
    monkeypatch.setattr(folder_users.os.path, "isdir", lambda path: True)

    with pytest.raises(folder_users.Unreadable):
        folder_users.running()
