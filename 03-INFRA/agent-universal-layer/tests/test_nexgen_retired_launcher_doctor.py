"""The doctor names what still points at a removed launcher, and the retired task Windows would not delete.

Fake home, fake `schtasks`: nothing here reads the real menu, shortcuts or Task Scheduler.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.checks import retired_checks  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402


@pytest.fixture
def home(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData" / "Roaming"))
    monkeypatch.setattr(retired_checks.retired_launchers.shutil, "which", lambda name: None)
    return tmp_path


def _write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _council_entry(home: Path) -> bytes:
    return f"[Desktop Entry]\nExec={(home / '.local/bin/council').as_posix()}\n".encode()


def test_an_entry_and_both_kinds_of_shortcut_are_named(home: Path) -> None:
    _write(home / ".local/share/applications/council.desktop", _council_entry(home))
    start = home / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs"
    _write(start / "Wide.lnk", b"L\x00" + r"..\..\.local\bin\Agent-Chrome.cmd".encode("utf-16-le"))
    _write(home / "Desktop" / "Ansi.lnk", b"L\x00C:\\Users\\u\\.local\\bin\\firecrawl-local.cmd\x00")
    _write(home / "Desktop" / "Other.lnk", b"L\x00C:\\Program Files\\x.exe\x00")

    outcome = retired_checks.check_retired_launcher_links(home)

    assert outcome.severity == Severity.WARN
    for name in ("council.desktop", "Wide.lnk", "Ansi.lnk"):
        assert name in outcome.message
    assert "Other.lnk" not in outcome.message
    assert outcome.action


def test_a_launcher_that_still_exists_is_nobodys_problem(home: Path) -> None:
    _write(home / ".local/bin/council", b"#!/bin/sh\n")
    _write(home / ".local/share/applications/council.desktop", _council_entry(home))

    assert retired_checks.check_retired_launcher_links(home).severity == Severity.OK


def _schtasks(monkeypatch, code: int) -> None:
    monkeypatch.setattr(retired_checks.sys, "platform", "win32")
    monkeypatch.setattr(retired_checks.scheduler, "host_mutations_disabled", lambda: False)
    monkeypatch.setattr(retired_checks.scheduler, "_run_external",
                        lambda args, **kwargs: subprocess.CompletedProcess(list(args), code, "", ""))


def test_the_retired_task_still_registered_comes_with_its_one_command(monkeypatch) -> None:
    _schtasks(monkeypatch, 0)

    outcome = retired_checks.check_retired_update_task()

    assert outcome.severity == Severity.WARN
    assert 'schtasks /Delete /TN "NeXgen Engine Update Check" /F' in outcome.action


def test_no_line_without_the_task(monkeypatch) -> None:
    _schtasks(monkeypatch, 1)

    assert retired_checks.check_retired_update_task() is None


def test_the_doctor_runs_both_checks(home: Path) -> None:
    from nexgen_core import doctor_registry

    registry = Path(doctor_registry.__file__).read_text(encoding="utf-8")

    assert 'run("host.retired_launcher_links"' in registry
    assert 'run("host.retired_update_task"' in registry
