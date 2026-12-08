"""The `agent-sync` link to a PowerShell script that no longer exists goes; anything else of that name stays."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import retired_leftovers  # noqa: E402 - sys.path shim for cloned checkout


def _link(home: Path, target: Path) -> Path:
    link = home / ".local" / "bin" / "agent-sync"
    link.parent.mkdir(parents=True)
    link.symlink_to(target)
    return link


def _retire(home: Path) -> list[str]:
    said: list[str] = []
    retired_leftovers.retire(home, home / "state", said.append)
    return said


def test_a_link_to_the_removed_script_is_removed(tmp_path):
    link = _link(tmp_path, tmp_path / "engine" / "03-INFRA" / "scripts" / "agent-sync.ps1")

    said = _retire(tmp_path)

    assert not link.is_symlink()
    assert any("agent-sync" in line for line in said)


def test_a_link_whose_script_exists_stays(tmp_path):
    script = tmp_path / "scripts" / "agent-sync.ps1"
    script.parent.mkdir()
    script.write_text("# mine\n", encoding="utf-8")
    link = _link(tmp_path, script)

    _retire(tmp_path)

    assert link.is_symlink()


def test_a_dangling_link_to_something_else_stays(tmp_path):
    link = _link(tmp_path, tmp_path / "my-own-tool.sh")

    _retire(tmp_path)

    assert link.is_symlink()


def test_a_real_file_of_that_name_stays(tmp_path):
    launcher = tmp_path / ".local" / "bin" / "agent-sync"
    launcher.parent.mkdir(parents=True)
    launcher.write_text("#!/bin/sh\n", encoding="utf-8")

    _retire(tmp_path)

    assert launcher.is_file()
