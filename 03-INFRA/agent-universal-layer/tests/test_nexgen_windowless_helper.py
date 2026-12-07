"""The one helper: flags only for a parent without a console, never for a command typed in a terminal."""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from types import SimpleNamespace

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import processes  # noqa: E402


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
