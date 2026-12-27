"""What this machine remembers between updates: the release it rejected, its unattended ceiling, its channel.

One job: the small state files of `nexgen update` and the questions asked of them. Each function takes the
`updater` module's view first (for the file names and for what a test replaces); `updater.py` keeps the names.
"""
from __future__ import annotations

import json
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from nexgen_core import update_channel
from nexgen_core.files import atomic_write_text
from nexgen_core.paths import resolve_state_dir
from nexgen_core.updater_errors import UpdateError
from nexgen_core.i18n import t


def state_dir(u, env: Mapping[str, str]) -> Path:
    """The machine state directory of the environment the updater was given.

    Read from `env`, not from the process: the heartbeat (and the tests) hand
    the updater a mapping built for one install, and the lock and the
    rejected-release memory must live with that install, not with whatever the
    process happens to inherit.
    """
    explicit = env.get("AGENT_STATE_DIR")
    return resolve_state_dir(override=Path(explicit) if explicit else None)


def read_rejected(u, state_dir: Path) -> dict[str, Any]:
    try:
        data = json.loads((state_dir / u.REJECTED_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="an unreadable record means nothing was rejected"
        return {}
    return data if isinstance(data, dict) else {}


def record_rejected(u, state_dir: Path, target: str, reason: str) -> None:
    try:
        atomic_write_text(
            state_dir / u.REJECTED_FILE,
            json.dumps({"target": target, "reason": reason[:500], "at": time.time()}, indent=2) + "\n",
        )
    except OSError:  # nexgen: allow reason="remembering is a courtesy; failing to would only mean one retry"
        pass


def clear_rejected(u, state_dir: Path) -> None:
    try:
        (state_dir / u.REJECTED_FILE).unlink()
    except OSError:  # nexgen: allow reason="a record that is already gone is what clearing wants"
        pass


def read_ceiling(u, state_dir: Path) -> str:
    """The ceiling this machine's owner chose; anything unreadable is "patch"."""
    try:
        value = (state_dir / u.CEILING_FILE).read_text(encoding="utf-8").strip().lower()
    except OSError:
        return "patch"
    return value if value in u.CEILINGS else "patch"


def assert_within_unattended_ceiling(u, current: str, target: str, ceiling: str = "patch") -> None:
    """Refuses an unattended jump larger than this machine's ceiling.

    The ceiling defaults to the smallest possible jump: same major, same
    minor. A minor or major release changes behaviour a human has not read
    about yet, so unattended mode declines it. A machine whose owner also
    writes the releases can raise it to "minor" (`--set-unattended-ceiling`);
    a major release is never taken unattended. The message names the
    recovery -- running the interactive command by hand -- not the check
    that failed, per the self-upgrader's contract.
    """
    current_major, current_minor, _ = update_channel.version_tuple(current)
    target_major, target_minor, _ = update_channel.version_tuple(target)
    allowed = target_major == current_major and (ceiling == "minor" or target_minor == current_minor)
    if not allowed:
        kind = "major" if target_major != current_major else "minor"
        raise UpdateError(
            f"unattended update refuses the jump from v{current} to {target} "
            f"({kind} version change, this machine's ceiling is {ceiling}); recover by running "
            f"'nexgen update --target {target.removeprefix('v')}' interactively "
            "to review the release notes and confirm it by hand"
        )


def remember_channel(u, state_dir: Path, channel: str) -> None:
    """Records the choice; a state file that cannot be written is a note, never a rollback."""
    try:
        update_channel.write_channel(state_dir, channel)
    except OSError as exc:  # nexgen: allow reason="a state file that cannot be written must not undo an update that already worked"
        print(f"nexgen update: WARNING: the channel choice was not recorded ({exc})", file=sys.stderr)


def rolled_back_before(u, state_dir: Path, target: str) -> bool:
    """True when an unattended update of this exact target already failed and was undone.

    `target` is the commit `_record_rejected` stores, not the moving channel's label.
    """
    if u._read_rejected(state_dir).get("target") != target:
        return False
    print(
        t("{target} was rolled back after a failed unattended update; unattended updates skip it. Review it, "
          "then run 'nexgen update --target {value}' to try again.",
          target=target, value=target.removeprefix('v'))
    )
    return True
