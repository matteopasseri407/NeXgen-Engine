"""The suite itself opens no window and never touches the machine's scheduled tasks."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import hidden_consoles
import pytest
from test_nexgen_windowless_guard import INFRA, LAYER


def test_a_detached_or_new_console_child_gets_a_hidden_console():
    assert hidden_consoles.hidden_flags(0x00000008, True) == 0x08000000
    assert hidden_consoles.hidden_flags(0x00000010, False) == 0x08000000
    assert hidden_consoles.hidden_flags(0, False) == 0x08000000
    assert hidden_consoles.hidden_flags(0, True) == 0


def test_the_task_scheduler_is_recognised():
    assert hidden_consoles.is_task_scheduler([r"C:\Windows\System32\schtasks.exe", "/Delete"])
    assert not hidden_consoles.is_task_scheduler(["git", "schtasks"])


@pytest.mark.skipif(os.name != "nt", reason="the wrapper is installed on Windows only")
def test_the_suite_refuses_the_real_task_scheduler():
    with pytest.raises(PermissionError):
        subprocess.run(["schtasks.exe", "/Query"], check=False)


#: What would put a window on screen even under `hidden_consoles`, or around it.
SHOWS_A_WINDOW = re.compile(
    r"(?:creationflags\s*=[^\n]*(?:DETACHED_PROCESS|CREATE_NEW_CONSOLE))"
    r"|(?:cmd(?:\.exe)?[\"', ]+/c[\"', ]+start\b)"
    r"|(?:Start-Process(?![^\n]*(?:-WindowStyle\s+Hidden|-NoNewWindow)))")


def test_no_test_or_script_asks_for_a_window():
    root = INFRA.parent
    paths = [p for p in (LAYER / "tests").rglob("*.py")] + list(INFRA.rglob("*.ps1")) + list(root.glob("*.ps1"))
    found = [f"{p.name}:{m.group(0)}" for p in paths if p.name != Path(__file__).name
             for m in SHOWS_A_WINDOW.finditer(p.read_text(encoding="utf-8-sig", errors="replace"))]
    assert found == []


def test_the_window_pattern_sees_what_it_is_for():
    assert SHOWS_A_WINDOW.search("Start-Process notepad")
    assert SHOWS_A_WINDOW.search("run(['cmd', '/c', 'start', 'x'])")
    assert not SHOWS_A_WINDOW.search("Start-Process x -WindowStyle Hidden")


def test_the_shared_conftest_hides_the_suite_children():
    assert "hidden_consoles.install()" in (LAYER / "tests" / "conftest.py").read_text(encoding="utf-8")
