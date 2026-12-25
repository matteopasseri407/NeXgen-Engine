"""What the Windows tasks run: the hidden VBS wrapper's text and the launcher it starts.

One job: find the installed `.cmd` shim and render the wrapper around it. Writing
the files and registering the tasks stay in `scheduler.py`.
"""
from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.processes import vbs_literal
from nexgen_core.scheduler_templates import _VBS_TEMPLATE


def _render_wrapper(
    *,
    script_path: Path,
    engine_root: Path,
    vault_data: Path,
    vault: Path,
    branch: str,
    mode: str,
) -> str:
    """Renders the hidden VBS wrapper without touching the filesystem."""

    def vbs_string(value: Path | str) -> str:
        return vbs_literal(str(value))

    return _VBS_TEMPLATE.format(
        script=vbs_string(script_path),
        engine_root=vbs_string(engine_root),
        vault_data=vbs_string(vault_data),
        vault=vbs_string(vault),
        branch=vbs_string(branch),
        mode=mode,
    )


def _scheduled_task_shim(home: Path, log: Callable[[str], None]) -> Path | None:
    """Find the existing launcher or report why no task can be installed."""
    # The shim `install_shims` wrote earlier in the cycle: current launcher
    # name first, the historical alias as fallback.
    script_path = home / ".local" / "bin" / "nexgen.cmd"
    if not script_path.is_file():
        script_path = home / ".local" / "bin" / "agent-sync.cmd"
    if not script_path.is_file():
        warning = t(
            "The scheduled task was not installed: {path} does not exist yet. "
            "Run 'nexgen init' to create it; the next run tries again.",
            path=script_path,
        )
        log(warning)
        print(warning, file=sys.stderr)
        return None

    return script_path
