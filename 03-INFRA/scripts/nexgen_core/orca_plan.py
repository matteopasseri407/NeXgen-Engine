"""The steps that prepare Orca for this machine, each with its state and who runs it.

nexgen: one-job reason="list the steps that take a machine from a bare Orca to the base team, each with its state, its command and who runs it"
One job: build the checklist `nexgen orca plan` prints. A bot reads it and runs
the steps one by one, asking before each; nothing here writes.

A step is `done`, `todo` or `not-applicable`, and says who runs its command: a
`bot` (it only proposes, and the person accepts the card) or the `person` (the
approval or the keyboard is theirs).
"""
from __future__ import annotations

import json
import os
import re
import shlex
import socket
import sys
from pathlib import Path

from nexgen_core import local_bots, team_plan
from nexgen_core.checks.local_models_checks import check_local_models
from nexgen_core.checks.orca_checks import _json, check_orca_secrets_deposit
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home
from nexgen_core.report import Severity
from nexgen_core.team_roles import Role

#: Where the plugin folder sits next to the engine's `03-INFRA`, and the manifest that names it.
PLUGIN_DIRNAME = "orca-plugin"
PLUGIN_MANIFEST = "orca-plugin.json"


def _step(step_id: str, status: str, who: str, command: str, note: str = "") -> dict:
    return {"id": step_id, "status": status, "who": who, "command": command, "note": note}


def _has_screen() -> bool:
    if sys.platform.startswith("linux"):
        return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return True


def _listed(state: team_plan.OrcaState, group: str, key: str) -> list[dict]:
    """What `orca <group> list --json` returns under `key`, or an empty list when Orca cannot say."""
    result = _json(state.binary, group, "list", "--json") if state.binary else None
    items = result.get(key) if result else None
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def _plugin_id(plugin_dir: Path | None) -> str | None:
    """The `id` the plugin's own manifest declares, or None when the folder or the manifest is not there."""
    if plugin_dir is None:
        return None
    try:
        manifest = json.loads((plugin_dir / PLUGIN_MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="a missing or broken manifest means there is no plugin to install from here"
        return None
    plugin_id = manifest.get("id") if isinstance(manifest, dict) else None
    return plugin_id if isinstance(plugin_id, str) and plugin_id else None


def _panel_step(state: team_plan.OrcaState, plugin_dir: Path | None) -> dict:
    """Installed when Orca lists a plugin whose id is the manifest's, whoever published it.

    Orca keys a plugin `<publisher>.<id>`: one installed from a folder is `local.<id>`. The command is the
    folder install with this machine's own path, so it is the one the person can run as printed.
    """
    plugin_id = _plugin_id(plugin_dir)
    if plugin_id is None:
        return _step("panel", "not-applicable", "person", "", t("This install carries no Orca plugin folder."))
    command = shlex.join(["orca", "plugin", "install", plugin_dir.as_posix()])
    if not _has_screen():
        return _step("panel", "not-applicable", "person", command, t("No screen here."))
    keys = {str(p.get("pluginKey", "")) for p in _listed(state, "plugin", "plugins")}
    installed = any(key == plugin_id or key.partition(".")[2] == plugin_id for key in keys)
    return _step("panel", "done" if installed else "todo", "person", command,
                 "" if installed else t("Orca asks the person to approve it."))


def _secrets_step(vault_data: Path, home: Path | None) -> dict:
    """The Orca server's secrets deposit, read by the doctor's own check (which writes nothing without --fix)."""
    command = "nexgen doctor --fix"
    if not sys.platform.startswith("linux"):
        return _step("server-secrets", "not-applicable", "person", command)
    outcome = check_orca_secrets_deposit(resolve_home(home), vault_data)
    if outcome.severity is Severity.OK:
        return _step("server-secrets", "done", "person", command)
    return _step("server-secrets", "todo", "person", command, outcome.message)


def _local_models_step() -> list[dict]:
    """One step, only on a machine that declares local models: whether the declaration is usable.

    The doctor's own check judges it; with no declaration file there is nothing to prepare and no step.
    """
    outcome = check_local_models()
    if outcome is None:
        return []
    command = "nexgen local status --json"
    if outcome.severity is Severity.OK:
        return [_step("local-models", "done", "person", command)]
    return [_step("local-models", "todo", "person", command, outcome.message)]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _automation_steps(core: list[Role], entries: list[dict], state: team_plan.OrcaState, host: str) -> list[dict]:
    have = {str(a.get("name")) for a in _listed(state, "automations", "automations")}
    steps = []
    for role, entry in zip(core, entries):
        for automation in role.automations:
            if entry["placement"] != "here":
                continue
            name = f"{entry['proposal']['name']}: {automation.name}"
            command = shlex.join(["orca", "automations", "create", "--name", name, "--trigger", automation.when,
                                  "--prompt", automation.asks, "--bot", entry["proposal"]["name"], "--json"])
            steps.append(_step(f"automation:{role.id}:{_slug(automation.name)}", "done" if name in have else "todo",
                               "bot", command, t("Needs the {bot} bot to exist first.", bot=entry["proposal"]["name"])
                               if entry["exists"] is not True else ""))
    return steps


def build_steps(core: list[Role], state: team_plan.OrcaState, vault_data: Path, host: str | None = None, *,
                plugin_dir: Path | None = None, home: Path | None = None,
                local_template: Role | None = None) -> list[dict]:
    """The checklist, in the order a person would do it."""
    host = host or socket.gethostname()
    present = state.binary is not None
    waiting = "" if present else t("Needs Orca first.")
    steps = [_step("orca", "done" if present else "todo", "person",
                   t("Install Orca from https://orca.dev and open it once"),
                   t("Orca {version}", version=state.version) if present else "")]
    steps += [_secrets_step(vault_data, home), _panel_step(state, plugin_dir)]
    steps += _local_models_step()
    steps += local_bots.bot_steps(local_template, state, vault_data, host)
    entries = team_plan.build_plan(core, state, vault_data, host)
    here = [e for e in entries if e["placement"] == "here"]
    base = [e for e in here if e["id"] != "machine"]
    steps.append(_step("team", "not-applicable" if not base else "done" if all(e["exists"] for e in base) else "todo",
                       "bot", "nexgen team offer", waiting))
    machine = next((e for e in here if e["id"] == "machine"), None)
    steps.append(_step("machine-bot", "not-applicable" if machine is None else "done" if machine["exists"] else "todo",
                       "bot", "nexgen team offer --role machine", waiting))
    return steps + _automation_steps(core, entries, state, host)
