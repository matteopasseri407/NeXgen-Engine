"""Arming the user timers once their unit files are written.

One job: reload the user daemon and enable the two timers, and when systemd refuses say it as a warning with
what to do next, so a sync never ticks a failure as done.
"""
from __future__ import annotations

import subprocess
from collections.abc import Callable

from nexgen_core.action_notes import WARN
from nexgen_core.i18n import t

Run = Callable[..., subprocess.CompletedProcess]


def activate(
    run: Run, systemctl: str, *, reload: bool, replaced_command: bool, log: Callable[[str], None],
) -> bool:
    """True when the daemon read the units and both timers are enabled."""
    healthy = True
    if reload:
        r = run([systemctl, "--user", "daemon-reload"], timeout=30)
        if r.returncode != 0:
            log(WARN + t(
                "systemd did not reload the user units: {reason}. Run 'systemctl --user daemon-reload' from a "
                "login session of this user, then 'nexgen sync'.",
                reason=(r.stderr or r.stdout).strip(),
            ))
            healthy = False
    if replaced_command:
        # The failed state belongs to the command just replaced: kept, the doctor after an update would count a
        # failure the update repaired, and undo it. Nothing to do when systemd refuses.
        run([systemctl, "--user", "reset-failed", "agent-sync.service"], timeout=30)
    r = run([systemctl, "--user", "enable", "--now", "agent-sync.timer", "agent-heartbeat.timer"], timeout=30)
    if r.returncode != 0:
        log(WARN + t(
            "The recurring check could not start: {reason}. On a machine without a screen, run "
            "'loginctl enable-linger $USER', then 'nexgen sync'.",
            reason=(r.stderr or r.stdout).strip(),
        ))
        healthy = False
    return healthy
