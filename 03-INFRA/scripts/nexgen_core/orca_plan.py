"""The steps that prepare Orca for this machine, each with its state and who runs it.

nexgen: one-job reason="list the steps that take a machine from a bare Orca to the base team, each with its state, its command and who runs it"
One job: build the checklist `nexgen orca plan` prints. A bot reads it and runs
the steps one by one, asking before each; nothing here writes.

A step is `done`, `todo` or `not-applicable`, and says who runs its command: a
`bot` (it only proposes, and the person accepts the card) or the `person` (the
approval or the keyboard is theirs).
"""
from __future__ import annotations

import re
import shlex
import socket
import sys
from pathlib import Path

from nexgen_core import local_bots, orca_panel, team_automations, team_models, team_plan
from nexgen_core.checks.local_models_checks import check_local_models
from nexgen_core.checks.orca_checks import _json, check_orca_secrets_deposit
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home
from nexgen_core.report import Severity
from nexgen_core.team_roles import Role

def _step(step_id: str, status: str, who: str, command: str, note: str = "") -> dict:
    return {"id": step_id, "status": status, "who": who, "command": command, "note": note}


def _listed(state: team_plan.OrcaState, group: str, key: str, binary: str | None = None) -> list[dict]:
    """What `orca <group> list --json` returns under `key`, or an empty list when Orca cannot say."""
    result = _json(binary or state.binary, group, "list", "--json") if (binary or state.binary) else None
    items = result.get(key) if result else None
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def _panel_step(state: team_plan.OrcaState, plugin_dir: Path | None) -> dict:
    """Done when Orca lists the shipped plugin and not an older version of it; the person runs the command."""
    panel = orca_panel.shipped(plugin_dir)
    if panel is None:
        return _step("panel", "not-applicable", "person", "", t("This install carries no Orca plugin folder."))
    panel_binary = state.panel_binary or (state.binary if not sys.platform.startswith("linux") else None)
    if not panel_binary:
        return _step("panel", "not-applicable", "person", panel.command, t("Orca Desktop is not installed here."))
    found = orca_panel.installed(_listed(state, "plugin", "plugins", panel_binary), panel)
    if found.older:
        note = t("Orca runs panel {installed}, this engine ships {shipped}.",
                 installed=found.older, shipped=panel.version)
    else:
        note = "" if found.present else t("Orca asks the person to approve it.")
    done = found.present and not found.older
    return _step("panel", "done" if done else "todo", "person", panel.command, note)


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


def _team_step(step_id: str, entries: list[dict], command: str, waiting: str) -> dict:
    """Done when every one of these roles has its bot; a step left to do says where its command works."""
    candidates = [e for e in entries if e.get("candidate")]
    status = "not-applicable" if not entries else "done" if all(e["exists"] and not e.get("candidate") for e in entries) else "todo"
    how = ""
    if candidates and len(entries) == 1:
        candidate = candidates[0]["candidate"]
        command = shlex.join(["nexgen", "team", "adopt", "--bot",
                              str(candidate.get("name") or candidate.get("id")), "--role", candidates[0]["id"]])
        how = t("This bot already exists; adopt it instead of creating another.")
    elif status == "todo":
        missing = "|".join(e["id"] for e in entries if not e["exists"] or e.get("candidate"))
        how = t("New card: run it from a bot's chat, the person presses Create. A bot Orca already has instead: "
                "nexgen team adopt --bot <name or id> --role {roles}", roles=missing)
    return _step(step_id, status, "bot", command, waiting or how)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _automation_steps(core: list[Role], entries: list[dict], state: team_plan.OrcaState,
                      vault_data: Path) -> list[dict]:
    """The team's automations; a tier file that cannot be used is one step of its own, never a lost checklist."""
    listed = _listed(state, "automations", "automations")
    problems = []
    try:
        models = team_models.load(vault_data)
    except team_models.ModelsError as exc:
        models = {}
        problems = [_step("team-models", "todo", "person", str(team_models.file_path(vault_data)), str(exc))]
    return problems + team_automations.automation_steps(core, entries, state, listed, models, _slug)


def build_steps(core: list[Role], state: team_plan.OrcaState, vault_data: Path, host: str | None = None, *,
                plugin_dir: Path | None = None, home: Path | None = None,
                local_template: Role | None = None, shared_rules: str = "") -> list[dict]:
    """The checklist, in the order a person would do it."""
    host = host or socket.gethostname()
    present = state.binary is not None
    waiting = "" if present else t("Needs Orca first.")
    steps = [_step("orca", "done" if present else "todo", "person",
                   t("Install Orca from https://orca.dev and open it once"),
                   t("Orca {version}", version=state.version) if present else "")]
    steps += [_secrets_step(vault_data, home), _panel_step(state, plugin_dir)]
    steps += _local_models_step()
    steps += local_bots.bot_steps(local_template, state, vault_data, host, shared_rules)
    entries = team_plan.build_plan(core, state, vault_data, host)
    here = [e for e in entries if e["placement"] == "here"]
    base = [e for e in here if e["id"] != "machine"]
    steps.append(_team_step("team", base, "nexgen team offer --run", waiting))
    machine = [e for e in here if e["id"] == "machine"]
    steps.append(_team_step("machine-bot", machine, "nexgen team offer --role machine --run", waiting))
    return steps + _automation_steps(core, entries, state, vault_data)
