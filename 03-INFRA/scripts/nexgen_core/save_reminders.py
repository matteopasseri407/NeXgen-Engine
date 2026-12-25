"""The save reminders' shared parts: the one switch, the sidecar, and an append-only hook registrar.

Three automatic reminders ask a model to save what cost work to learn: the vault briefing at a
resumed session (Claude), a line before the context is summarized, and one at the end of a long
session that wrote nothing to the vault. This module owns what every CLI adapter shares: whether
they are on (`save_reminders` in the private permission manifest, on unless it says false), their
threshold, the other switch for the cleanup of Orca workers that travels on the same hooks (`worker_cleanup`), the sidecar the hook script reads, and how a handler is put into a CLI's hook list
without moving anything that is not ours. Each adapter owns where its CLI keeps that list.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
# Bound here: stand-ins for `shutil.which` fake the CLIs, not the runtime the hooks need.
from shutil import which
from typing import Any

from nexgen_core.i18n import t

SCRIPT_NAME = "nexgen-save-reminder.mjs"
SCAN_NAME = "nexgen-save-scan.mjs"
LEDGER_NAME = "nexgen-save-ledger.mjs"
DUE_NAME = "nexgen-save-due.mjs"
RESUME_NAME = "nexgen-save-resume.mjs"
SESSION_NAME = "nexgen-save-session.mjs"
WORKER_NAME = "nexgen-worker.mjs"
#: The files a CLI needs for the reminder script to run: it imports the log reader, the register and the rule beside it.
REMINDER_SOURCES = (SCRIPT_NAME, SCAN_NAME, LEDGER_NAME, DUE_NAME, RESUME_NAME, SESSION_NAME, WORKER_NAME)
CONFIG_NAME = "nexgen-save-reminder.config.json"
CHECKPOINT_NAME = "claude-vault-checkpoint.mjs"
BRIEFING_NAME = "vault-briefing.txt"
#: Forty calls is work worth one sentence: the reminder is not a running commentary on a long chat.
DEFAULT_THRESHOLD = 40
#: The folder of the workers' own folders under the temporary folder, per user where that folder is shared.
#: The hooks read it from the sidecar, so the name is written here only.
WORKER_FOLDER = f"nexgen-{os.getuid()}" if hasattr(os, "getuid") else "nexgen"
HOOK_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class ReminderSettings:
    """Whether the reminders are on, and how many tool calls make a session worth one."""

    enabled: bool = True
    threshold: int = DEFAULT_THRESHOLD
    cleanup: bool = True

    @property
    def deployed(self) -> bool:
        """Whether the hooks are needed at all: each script then does only what is switched on."""
        return self.enabled or self.cleanup


def read_settings(vault_data: Path) -> ReminderSettings:
    """The switches, from the private permission manifest: `save_reminders: false` turns every reminder off,
    `worker_cleanup: false` the cleanup of what Orca workers create.

    `save_reminder_tool_calls` sets the threshold. A missing or unreadable manifest, or a value that is
    not what it should be, means the default: the reminders are part of the product, so a broken file
    never silently turns them off.
    """
    import yaml  # not at the top: the installer reads the runtimes before the engine's environment exists

    manifest = vault_data / "03-INFRA" / "agent-universal-layer" / "permissions" / "manifest.yaml"
    try:
        raw = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):  # nexgen: allow reason="no readable manifest means the defaults; the permissions phase reports an unreadable manifest itself"
        return ReminderSettings()
    if not isinstance(raw, dict):
        return ReminderSettings()
    calls = raw.get("save_reminder_tool_calls")
    return ReminderSettings(
        enabled=raw.get("save_reminders") is not False,
        threshold=calls if isinstance(calls, int) and not isinstance(calls, bool) and calls > 0 else DEFAULT_THRESHOLD,
        cleanup=raw.get("worker_cleanup") is not False,
    )


def node_available() -> bool:
    """Whether the hooks can start at all: every reminder is a `node` script, and Node is optional."""
    return which("node") is not None


def hook_texts() -> dict[str, str]:
    """Everything a reminder hook says, in the engine's language: one short sentence each.

    A person may read any of them, so none carries detail: what counts as a durable fact is already in
    the rules and in the vault-save skill. The scripts hold no text of their own, except the briefing's
    English copy in `vault-briefing.txt` for a script deployed without its sidecar.
    """
    return {
        "briefing": t("NeXgen: if the task touches the user's world, first do one targeted Vault read (rule 'Probe first')."),
        "resumed": t("NeXgen: context just summarized: save to the Vault any lasting fact still unsaved (skill vault-save), then carry on."),
        "summary": t("NeXgen: in the summary, list the lasting facts not yet saved to the Vault, to be saved at the next turn."),
        "compactNotice": t("NeXgen: the context is being summarized; if nothing then reaches the Vault, a reminder follows."),
        "afterSummary": t("NeXgen: nothing saved to the Vault since the summary: save what lasts (skill vault-save), or say there is nothing."),
        "stop": t("NeXgen: before closing, save to the Vault what will still matter (skill vault-save); if nothing, say so and go on."),
    }


def _worker_command() -> list[str]:
    """The engine's Python and the program the worker hook starts; `pythonw`, where it exists, has no console."""
    windowless = Path(sys.executable).with_name("pythonw.exe")
    python = windowless if windowless.is_file() else Path(sys.executable)
    return [str(python), str(Path(__file__).with_name("worker_trace.py"))]


def config_text(settings: ReminderSettings, state_dir: Path) -> str:
    """The sidecar the hooks read on every call: switch, threshold, where they keep their marks, what they say."""
    config = {
        "enabled": settings.enabled, "threshold": settings.threshold, "stateDir": str(state_dir), "texts": hook_texts(),
        "worker": _worker_command(), "cleanup": settings.cleanup, "workerFolder": WORKER_FOLDER,
    }
    return json.dumps(config, indent=2) + "\n"


def append_handler(groups: list[Any], command: str) -> bool:
    """Make sure a handler running `command` is in `groups`, adding it LAST; True when anything changed.

    A handler already there is repaired where it stands and never moved, and no other group is
    touched: Codex records consent by the position of a hook, so a registrar that reorders hands
    its neighbours' consent to the wrong hook.
    """
    wanted = {"type": "command", "command": command, "timeout": HOOK_TIMEOUT_SECONDS}
    for group in groups:
        hooks = group.get("hooks") if isinstance(group, dict) else None
        for handler in hooks if isinstance(hooks, list) else []:
            if isinstance(handler, dict) and handler.get("command") == command:
                if handler == wanted:
                    return False
                handler.clear()
                handler.update(wanted)
                return True
    groups.append({"hooks": [wanted]})
    return True


def drop_handlers(groups: list[Any], needles: tuple[str, ...]) -> bool:
    """Remove the handlers whose command names one of our scripts, and the groups that held only those."""
    changed = False
    for group in list(groups):
        hooks = group.get("hooks") if isinstance(group, dict) else None
        if not isinstance(hooks, list):
            continue
        ours = [h for h in hooks if isinstance(h, dict) and any(n in str(h.get("command", "")) for n in needles)]
        if not ours:
            continue
        hooks[:] = [h for h in hooks if not any(h is mine for mine in ours)]
        if not hooks:
            groups.remove(group)
        changed = True
    return changed


def handler_registered(groups: Any, needle: str) -> bool:
    """Whether any handler in `groups` runs a command that names `needle` (read-only, tolerant)."""
    for group in groups if isinstance(groups, list) else []:
        hooks = group.get("hooks") if isinstance(group, dict) else None
        for handler in hooks if isinstance(hooks, list) else []:
            if isinstance(handler, dict) and needle in str(handler.get("command", "")):
                return True
    return False
