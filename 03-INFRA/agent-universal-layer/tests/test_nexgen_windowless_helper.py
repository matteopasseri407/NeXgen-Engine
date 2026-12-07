"""The one helper: flags only for a parent without a console, never for a command typed in a terminal."""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import processes, release_trust  # noqa: E402


def _on_windows(monkeypatch, *, console: bool):
    monkeypatch.setattr(processes, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(processes, "_has_console", lambda: console, raising=False)


def test_a_command_with_a_console_is_left_as_it_is(monkeypatch):
    _on_windows(monkeypatch, console=True)
    assert processes.no_window_kwargs() == {}


def test_a_parent_without_a_console_gets_a_windowless_child(monkeypatch):
    _on_windows(monkeypatch, console=False)
    assert processes.no_window_kwargs()["creationflags"] == 0x08000000


def test_nothing_changes_outside_windows(monkeypatch):
    monkeypatch.setattr(processes, "os", SimpleNamespace(name="posix"))
    assert processes.no_window_kwargs() == {}


def test_a_system_without_windll_counts_as_having_no_console(monkeypatch):
    """A test that only says "nt" runs on Linux, where `ctypes.windll` does not exist."""
    monkeypatch.setattr(processes, "os", SimpleNamespace(name="nt"))
    monkeypatch.delattr(ctypes, "windll", raising=False)
    assert processes.no_window_kwargs()["creationflags"] == 0x08000000


@pytest.mark.parametrize("helper", [processes.no_window_kwargs, release_trust._no_window_kwargs])
def test_a_console_without_a_window_is_still_a_console(monkeypatch, helper):
    kernel32 = SimpleNamespace(GetConsoleCP=lambda: 850, GetConsoleWindow=lambda: 0)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=kernel32), raising=False)
    monkeypatch.setattr(sys.modules[helper.__module__], "os", SimpleNamespace(name="nt"))
    assert helper() == {}


#: An engine started hidden with its output piped, starting a child that inherits that output.
#: `-S`: no site customisation of this machine's interpreter changes how it starts that child.
HIDDEN_ENGINE = """import subprocess, sys
sys.path.insert(0, sys.argv[1])
from nexgen_core.processes import no_window_kwargs
subprocess.run([sys.executable, "-c", "print('from-the-child')"], check=True, **no_window_kwargs())
"""


@pytest.mark.skipif(os.name != "nt", reason="hidden consoles are a Windows behavior")
def test_a_hidden_engine_keeps_the_output_its_child_inherits():
    done = subprocess.run(
        [sys.executable, "-S", "-c", HIDDEN_ENGINE, str(SCRIPTS_DIR)], capture_output=True, text=True,
        stdin=subprocess.DEVNULL, timeout=60, check=False, creationflags=0x08000000,
    )
    assert done.stdout.strip() == "from-the-child", done.stderr
