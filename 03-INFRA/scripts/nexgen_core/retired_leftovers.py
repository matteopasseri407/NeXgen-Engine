"""What 4.0 retired and an upgraded machine still carries.

One job: run, once per sync, each step that takes a retired piece off this machine. Every step recognises its
own leftovers, does nothing on a machine that has none, and a step that fails does not stop the others.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from nexgen_core import (
    retired_claude_plugin,
    retired_dangling_link,
    retired_openclaw,
    retired_nightly_schedule,
    retired_shell_hook,
    retired_state_files,
)
from nexgen_core.action_notes import WARN
from nexgen_core.i18n import t


def retire(home: Path, state_dir: Path, log: Callable[[str], None]) -> None:
    """Runs every retirement step."""
    steps = (
        ("OpenClaw", lambda: retired_openclaw.retire(home, state_dir, log)),
        ("the old nightly schedule", lambda: retired_nightly_schedule.retire(home, log)),
        ("Claude Code", lambda: retired_claude_plugin.retire(home, state_dir, log)),
        ("the shell profiles", lambda: retired_shell_hook.retire(home, log)),
        ("the state files", lambda: retired_state_files.retire(home, state_dir, log)),
        ("the old agent-sync link", lambda: retired_dangling_link.retire(home, log)),
    )
    for name, step in steps:
        try:
            step()
        except Exception as exc:  # noqa: BLE001 - one leftover that cannot go never fails the sync
            log(WARN + t("Could not remove what an older version left for {name} ({error})",
                         name=name, error=type(exc).__name__))
