"""A menu entry that pointed at a launcher the engine retired is rewritten to the program, or left alone.

GNOME hides an entry whose `Exec` names a file that is gone: with `agent-chrome` removed, Chrome and every
web app disappeared from the menu. Everything here happens in a fake home; the browser is a name `which`
is told to find, never started.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import retired_launchers  # noqa: E402

CHROME = "/usr/bin/google-chrome-stable"


@pytest.fixture
def home(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.delenv("AGENT_CHROME_PROFILE", raising=False)
    monkeypatch.setattr(retired_launchers.shutil, "which",
                        lambda name: CHROME if name == "google-chrome-stable" else None)
    (tmp_path / ".config" / "chrome-agent-debug").mkdir(parents=True)
    return tmp_path


def _entry(home: Path, text: str, name: str = "chrome-app.desktop") -> Path:
    path = home / ".local" / "share" / "applications" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def _launcher(home: Path) -> Path:
    return home / ".local" / "bin" / "agent-chrome"


def _flags(home: Path) -> str:
    profile = (home / ".config" / "chrome-agent-debug").as_posix()
    return f"--user-data-dir={profile} --no-first-run --class=Google-chrome"


def test_exec_and_tryexec_are_rewritten_with_the_same_profile_and_no_debug_port(home: Path) -> None:
    old = (f"[Desktop Entry]\nName=Mail\nTryExec={_launcher(home)}\n"
           f"Exec={_launcher(home)} --app-id=abc --remote-debugging-port=9222 %U\n"
           f"[Desktop Action new]\nExec=\"{_launcher(home)}\"\n")
    entry = _entry(home, old)
    notes: list[str] = []

    retired_launchers.repair_desktop_entries(home, notes.append)

    assert entry.read_bytes().decode("utf-8") == (
        f"[Desktop Entry]\nName=Mail\nTryExec={CHROME}\n"
        f"Exec={CHROME} {_flags(home)} --app-id=abc %U\n"
        f"[Desktop Action new]\nExec={CHROME} {_flags(home)}\n"
    )
    copies = [p for p in entry.parent.iterdir() if p != entry]
    assert [p.read_bytes().decode("utf-8") for p in copies] == [old]
    assert not copies[0].name.endswith(".desktop")
    assert len(notes) == 1

    retired_launchers.repair_desktop_entries(home, notes.append)
    assert len(notes) == 1


def test_an_entry_with_its_own_profile_keeps_only_that_one(home: Path) -> None:
    entry = _entry(home, f"[Desktop Entry]\nExec={_launcher(home)} --user-data-dir=/data/mine\n")

    retired_launchers.repair_desktop_entries(home, lambda _m: None)

    assert entry.read_text(encoding="utf-8") == (
        f"[Desktop Entry]\nExec={CHROME} --no-first-run --class=Google-chrome --user-data-dir=/data/mine\n"
    )


@pytest.mark.parametrize("line", [
    "Exec={launcher} --heal",
    "Exec=env LANG=C {launcher} %U",
    "Exec=sh -c \"{launcher} %U\"",
    "Exec={home}/.local/bin/council run",
])
def test_what_cannot_be_decided_is_left_as_it_is(home: Path, line: str) -> None:
    text = "[Desktop Entry]\n" + line.format(launcher=_launcher(home), home=home) + "\n"
    entry = _entry(home, text)

    retired_launchers.repair_desktop_entries(home, lambda _m: None)

    assert entry.read_text(encoding="utf-8") == text
    assert list(entry.parent.iterdir()) == [entry]


def test_nothing_is_touched_without_the_profile_or_while_the_launcher_exists(home: Path) -> None:
    text = f"[Desktop Entry]\nExec={_launcher(home)} %U\n"
    entry = _entry(home, text)
    _launcher(home).parent.mkdir(parents=True)
    _launcher(home).write_text("#!/bin/sh\n", encoding="utf-8")
    retired_launchers.repair_desktop_entries(home, lambda _m: None)
    assert entry.read_text(encoding="utf-8") == text

    _launcher(home).unlink()
    (home / ".config" / "chrome-agent-debug").rmdir()
    retired_launchers.repair_desktop_entries(home, lambda _m: None)
    assert entry.read_text(encoding="utf-8") == text


def test_the_localised_desktop_folder_and_windows_line_endings(home: Path) -> None:
    (home / ".config" / "user-dirs.dirs").write_text('XDG_DESKTOP_DIR="$HOME/Scrivania"\n', encoding="utf-8")
    entry = home / "Scrivania" / "chrome.desktop"
    entry.parent.mkdir()
    entry.write_bytes(b"[Desktop Entry]\r\nExec=agent-chrome\r\n")

    retired_launchers.repair_desktop_entries(home, lambda _m: None)

    assert entry.read_bytes() == f"[Desktop Entry]\r\nExec={CHROME} {_flags(home)}\r\n".encode()


def test_the_guard_repairs_the_entries_after_removing_the_launcher(home: Path, monkeypatch) -> None:
    from nexgen_core import guard, shims

    order: list[str] = []
    monkeypatch.setattr(shims, "install_shims", lambda **kwargs: order.append("shims"))
    monkeypatch.setattr(retired_launchers, "repair_desktop_entries", lambda h, log: order.append(f"repair {h}"))
    cycle = guard.GuardRunner.__new__(guard.GuardRunner)
    cycle.home = home

    cycle._phase_launchers([])

    assert order == ["shims", f"repair {home}"]
