"""The Orca CLI is started without a console window: `sync` and the doctor call it from windowless parents."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core.checks import orca_checks  # noqa: E402
from nexgen_core.cli import team_cmds  # noqa: E402


@pytest.mark.skipif(os.name != "nt", reason="hidden consoles are a Windows behavior")
@pytest.mark.parametrize("call", [
    lambda: orca_checks._run("orca-synthetic", "plugin", "list"),
    lambda: team_cmds._hand_to_orca(["orca", "bot", "create"], "orca-synthetic"),
], ids=["read", "offer"])
def test_the_orca_cli_starts_hidden(monkeypatch, call):
    captured: dict = {}

    def fake_run(argv, **kwargs):
        captured.update(kwargs)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    call()

    assert captured.get("creationflags", 0) & 0x08000000
