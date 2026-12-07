"""The steps that prepare Orca for this machine, each with its state and who runs it.

nexgen: one-job reason="list the steps that take a machine from a bare Orca to the base team, each with its state, its command and who runs it"
One job: build the checklist `nexgen orca plan` prints. A bot reads it and runs
the steps one by one, asking before each; nothing here writes.

A step is `done`, `todo` or `not-applicable`, and says who runs its command: a
`bot` (it only proposes, and the person accepts the card) or the `person` (the
approval or the keyboard is theirs).
"""
from __future__ import annotations

import os
import re
import shlex
import socket
import sys
from pathlib import Path

from nexgen_core import team_plan
from nexgen_core.checks.orca_checks import _json
from nexgen_core.i18n import t
from nexgen_core.team_roles import Role

#: The catalog id of the NeXgen panel plugin; Orca asks the person to approve it.
PANEL_PLUGIN = "nexgen.panel"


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


def build_steps(core: list[Role], state: team_plan.OrcaState, vault_data: Path, host: str | None = None) -> list[dict]:
    """The checklist, in the order a person would do it."""
    host = host or socket.gethostname()
    present = state.binary is not None
    waiting = "" if present else t("Needs Orca first.")
    steps = [_step("orca", "done" if present else "todo", "person",
                   t("Install Orca from https://orca.dev and open it once"),
                   t("Orca {version}", version=state.version) if present else "")]
    linux = sys.platform.startswith("linux")
    steps.append(_step("server-secrets", "todo" if linux else "not-applicable", "person", "nexgen doctor --json --summary",
                       t("The doctor does not check yet that the Orca server has the secrets the bots need: confirm it by hand.")
                       if linux else ""))
    if _has_screen():
        installed = any("nexgen" in str(p.get("pluginKey", "")).lower() for p in _listed(state, "plugin", "plugins"))
        steps.append(_step("panel", "done" if installed else "todo", "person", f"orca plugin install {PANEL_PLUGIN}",
                           t("Orca asks the person to approve it.") if not installed else ""))
    else:
        steps.append(_step("panel", "not-applicable", "person", f"orca plugin install {PANEL_PLUGIN}", t("No screen here.")))
    entries = team_plan.build_plan(core, state, vault_data, host)
    here = [e for e in entries if e["placement"] == "here"]
    base = [e for e in here if e["id"] != "machine"]
    steps.append(_step("team", "not-applicable" if not base else "done" if all(e["exists"] for e in base) else "todo",
                       "bot", "nexgen team offer", waiting))
    machine = next((e for e in here if e["id"] == "machine"), None)
    steps.append(_step("machine-bot", "not-applicable" if machine is None else "done" if machine["exists"] else "todo",
                       "bot", "nexgen team offer --role machine", waiting))
    return steps + _automation_steps(core, entries, state, host)
