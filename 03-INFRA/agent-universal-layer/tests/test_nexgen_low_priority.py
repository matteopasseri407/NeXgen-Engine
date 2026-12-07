"""Heavy engine work runs below normal priority, and so does everything it starts.

A child process asks for the low priority the way `check_engine` does, then starts a
child of its own and reports what that one really got from the system.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

from nexgen_core import processes
from nexgen_core.processes import no_window_kwargs

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"

REPORT = """\
import os
if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.GetPriorityClass.argtypes = [wintypes.HANDLE]
    print(k.GetPriorityClass(k.GetCurrentProcess()))
else:
    print(os.nice(0))
"""

PARENT = """\
import subprocess, sys
sys.path.insert(0, sys.argv[1])
from nexgen_core.processes import lower_priority, no_window_kwargs
changed = lower_priority()
lower_priority()  # a nested run asks again: it must not sink further
child = subprocess.run([sys.executable, "-c", sys.argv[2]], capture_output=True, text=True, **no_window_kwargs())
print(changed, child.stdout.strip())
"""

LOW = "16384" if os.name == "nt" else "10"


def _run(**env: str) -> list[str]:
    base = {k: v for k, v in os.environ.items() if k not in ("CI", processes.LOW_PRIORITY_VAR)}
    done = subprocess.run([sys.executable, "-c", PARENT, str(SCRIPTS), REPORT], capture_output=True, text=True,
                          env={**base, **env}, timeout=60, check=True, **no_window_kwargs())
    return done.stdout.split()


def _own_priority() -> str:
    done = subprocess.run([sys.executable, "-c", REPORT], capture_output=True, text=True, timeout=60,
                          check=True, **no_window_kwargs())
    return done.stdout.strip()


def test_a_child_of_a_lowered_process_really_starts_at_low_priority():
    assert _run() == ["True", LOW]


@pytest.mark.parametrize("env", [{"NEXGEN_LOW_PRIORITY": "0"}, {"CI": "true"}])
def test_switched_off_or_in_ci_the_priority_stays_as_it_was(env):
    assert _run(**env) == ["False", _own_priority()]


def test_a_system_that_refuses_is_not_an_error(monkeypatch, pretend_os):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv(processes.LOW_PRIORITY_VAR, raising=False)

    def refuse(_increment):
        raise PermissionError("not allowed")

    pretend_os(processes, "posix")
    monkeypatch.setattr(os, "nice", refuse, raising=False)

    assert processes.lower_priority() is False


def test_the_check_lowers_itself_before_it_starts_anything(monkeypatch):
    spec = importlib.util.spec_from_file_location("check_engine_priority", SCRIPTS / "check_engine.py")
    check_engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check_engine)
    seen: list[str] = []
    monkeypatch.setattr(check_engine, "lower_priority", lambda: seen.append("lowered"))
    monkeypatch.setattr(check_engine.subprocess, "run",
                        lambda *a, **k: seen.append("run") or subprocess.CompletedProcess(a, 0))

    assert check_engine.main() == 0
    assert seen == ["lowered", "run", "run", "run"]
