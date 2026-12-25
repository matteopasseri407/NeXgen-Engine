"""What the engine leaves running in the background shows no window, counted on a real Windows desktop.

The gate and the models outlive the terminal that starts them. On Windows a venv's `python.exe` starts the real Python as a
child: detached with no console at all, that child opens a console of its own, which Windows 11 shows as a Terminal
window. The flags are checked first, so a launch that would open one is refused before anything starts.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.processes import no_window_kwargs  # noqa: E402
from nexgen_local import gate, model_slot  # noqa: E402

NO_WINDOW, DETACHED, NEW_CONSOLE, NEW_GROUP = 0x08000000, 0x00000008, 0x00000010, 0x00000200
CONSOLE_CLASSES = ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "PseudoConsoleWindow")
#: Stands in for the gate: says it ran and leaves by itself, with exit 0, so a window would close too.
FAKE = "import pathlib, sys, time; pathlib.Path(sys.argv[1]).write_text('ran'); time.sleep(1.0)"


def console_windows() -> set[int]:
    """The console and Terminal windows a person can see right now; none where Windows is not."""
    if os.name != "nt":
        return set()
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    found: set[int] = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(handle, _):
        name = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(handle, name, 128)
        if name.value in CONSOLE_CLASSES and user32.IsWindowVisible(handle):
            found.add(handle)
        return True

    user32.EnumWindows(each, 0)
    return found


def started_by(monkeypatch, module, spawn, fake: list[str]) -> tuple[dict, list]:
    """Run the real launcher with its command swapped for `fake`; returns the flags it asked and the processes."""
    real, asked, procs = subprocess.Popen, {}, []

    def swap(argv, **kwargs):
        asked.update(kwargs)
        if os.name == "nt":
            flags = kwargs.get("creationflags", 0)
            assert not flags & (DETACHED | NEW_CONSOLE), "its own children would open a visible window"
            assert flags & NO_WINDOW
        else:
            assert kwargs["start_new_session"]
        procs.append(real(fake, **kwargs))
        return procs[-1]

    with monkeypatch.context() as patch:
        patch.setattr(module.subprocess, "Popen", swap)
        spawn()
    return asked, procs


@pytest.mark.parametrize("which", ["gate", "model"])
def test_a_background_launch_through_a_venv_opens_no_window(which, tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_STATE_DIR", str(tmp_path / "state"))
    venv = tmp_path / "venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True, timeout=120,
                   stdin=subprocess.DEVNULL, **no_window_kwargs())
    report = tmp_path / "ran.txt"
    fake = [str(venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")), "-c", FAKE, str(report)]
    before = console_windows()
    if which == "gate":
        asked, procs = started_by(monkeypatch, gate, gate._spawn, fake)
    else:
        spec = type("Spec", (), {"name": "fake", "start": fake})()
        asked, procs = started_by(monkeypatch, model_slot, lambda: model_slot._spawn(spec), fake)
    seen: set[int] = set()
    while procs[0].poll() is None:
        seen |= console_windows() - before
        time.sleep(0.05)
    assert report.read_text() == "ran"
    assert not seen, f"{len(seen)} console window(s) appeared"
    assert asked.get("start_new_session") or asked["creationflags"] & NEW_GROUP


def test_no_engine_launch_is_left_without_a_console():
    """The one way to stay in the background is `processes.detached_kwargs`."""
    engine = SCRIPTS_DIR.parent
    found = [p.name for p in engine.rglob("*.py") if "tests" not in p.parts
             and "subprocess.DETACHED_PROCESS" in p.read_text(encoding="utf-8", errors="replace")]
    assert found == []
