"""Shell setup advice is printed only when the installed command is off PATH."""
from __future__ import annotations

import os
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from nexgen_core.install_path import path_setup_note  # noqa: E402
import nexgen_core.install_path as install_path  # noqa: E402


def test_bash_gets_the_line_for_its_startup_file(tmp_path, monkeypatch):
    monkeypatch.setattr(install_path, "IS_WINDOWS", False)
    note = path_setup_note({"HOME": str(tmp_path), "PATH": "/usr/bin", "SHELL": "/bin/bash"})

    assert note == ('To use nexgen in a new shell, add this line to ~/.bashrc: '
                    'export PATH="$HOME/.local/bin:$PATH"')


def test_fish_gets_its_native_path_command(tmp_path, monkeypatch):
    monkeypatch.setattr(install_path, "IS_WINDOWS", False)
    note = path_setup_note({"HOME": str(tmp_path), "PATH": "/usr/bin", "SHELL": "/usr/bin/fish"})

    assert note == ('To use nexgen in a new shell, add this line to ~/.config/fish/config.fish: '
                    'fish_add_path "$HOME/.local/bin"')


def test_bash_executable_path_uses_bashrc(tmp_path, monkeypatch):
    monkeypatch.setattr(install_path, "IS_WINDOWS", False)

    note = path_setup_note({"HOME": str(tmp_path), "PATH": "/usr/bin", "SHELL": r"C:\Program Files\Git\bin\bash.exe"})

    assert "~/.bashrc" in note


def test_no_advice_when_local_bin_is_already_on_path(tmp_path, monkeypatch):
    monkeypatch.setattr(install_path, "IS_WINDOWS", False)
    local_bin = tmp_path / ".local" / "bin"

    assert path_setup_note({"HOME": str(tmp_path), "PATH": f"/usr/bin{os.pathsep}{local_bin}",
                            "SHELL": "/bin/bash"}) == ""
