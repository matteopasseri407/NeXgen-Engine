"""Takes back the native Claude Code plugin 3.x could install.

One job: with `plugins.claude.enabled` on, 3.x delivered the guard, the servers and the skills as one plugin and
its classic writers stood down. 4.0 only has the classic writers, so a plugin still installed registers all three
twice. The engine's own install marker is the proof the plugin is its own; Claude Code's commands remove it.
"""
from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.paths import claude_config_dir
from nexgen_core.retired_openclaw import Run, Which, run_command
from nexgen_core.scheduler import host_mutations_disabled

PLUGIN_ID = "nexgen@nexgen-engine"
MARKETPLACE = "nexgen-engine"
COMMANDS = (("plugin", "uninstall", PLUGIN_ID, "--scope", "user"),
            ("plugin", "marketplace", "remove", MARKETPLACE))


def tree(state_dir: Path) -> Path:
    """The marketplace folder 3.x generated."""
    return state_dir / "plugins" / "claude"


def installed_by_engine(state_dir: Path) -> bool:
    """The marker was written only after `claude plugin install` succeeded."""
    return (tree(state_dir) / ".nexgen-install.json").is_file()


def retire(home: Path, state_dir: Path, log: Callable[[str], None], *,
           run: Run | None = None, which: Which = shutil.which) -> None:
    """Uninstalls, then drops the generated folder; what Claude Code refuses stays for the doctor."""
    if not installed_by_engine(state_dir):
        return
    if run is None:
        if host_mutations_disabled():
            return
        run = run_command
    exe = which("claude")
    if not exe:
        return
    accepted = [run([exe, *command]).returncode == 0 for command in COMMANDS]
    if not all(accepted) and _still_registered(home):
        return
    shutil.rmtree(tree(state_dir))
    log(t("Claude Code: removed the old NeXgen plugin, which registered the guard, servers and skills twice"))


def _still_registered(home: Path) -> bool:
    """Whether Claude Code's own plugin records still name it (a refusal for something already gone is not one)."""
    folder = claude_config_dir(home) / "plugins"
    for name in ("installed_plugins.json", "known_marketplaces.json"):
        try:
            if MARKETPLACE in (folder / name).read_text(encoding="utf-8", errors="replace"):
                return True
        except FileNotFoundError:  # nexgen: allow reason="no record file means Claude Code names nothing there"
            continue
    return False
