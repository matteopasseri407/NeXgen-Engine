"""One bot per declared local model, proposed as a card like the rest of the team.

nexgen: one-job reason="turn each model this machine declares into the offer of its own bot"
One job: derive from the team's `local` role one role per declared model, with the rules that bot
must follow, and list the `orca bot create --offer` command of each as a step of `nexgen orca plan`.
It only reads: the bot exists when the person presses Create. A machine with no declaration gets none.
"""
from __future__ import annotations

import shlex
from dataclasses import replace
from pathlib import Path

from nexgen_core import team_plan
from nexgen_core.i18n import t
from nexgen_core.team_roles import Role
from nexgen_local.models_config import ModelsConfigError, ModelSpec, load_models, models_file

#: The CLI the card proposes: the one the engine gives every declared llama.cpp model to.
AGENT = "opencode"


def _soul(spec: ModelSpec) -> str:
    """What the model's bot is told, whatever the model."""
    return (
        f"You are the bot of the local model {spec.name}, which runs on this computer as `{spec.opencode_model}`. "
        "Before every job run `nexgen local status --json`: if `safe` is false, say what `problems` says and stop. "
        f"Then turn your model on with `nexgen local use {spec.name} --json`. If it is refused (exit code 3), say who "
        "holds the machine and until when: no `--force`, never start a model by hand.\n"
        "Change nothing outside this chat until the person says you may. "
        "Save durable facts to the Vault without being asked. "
        "Secrets never go in chat: name the missing key, never ask for or repeat a value."
    )


def model_role(template: Role, spec: ModelSpec) -> Role:
    """The `local` role narrowed to one model."""
    return replace(template, id=f"local-{spec.name}", name=f"Local {spec.name}",
                   purpose=f"Works with the model {spec.name} on this computer, without spending the plans.",
                   soul=_soul(spec), automations=())


def _declared() -> list[ModelSpec]:
    if not models_file().is_file():
        return []
    try:
        return load_models()
    except ModelsConfigError:  # nexgen: allow reason="the local-models step of the same plan reports a broken declaration"
        return []


def bot_steps(template: Role | None, state: team_plan.OrcaState, vault_data: Path, host: str) -> list[dict]:
    """One step per declared model: done when its bot exists, else the card that proposes it."""
    if template is None:
        return []
    steps = []
    for spec in _declared():
        role = model_role(template, spec)
        entry = team_plan.build_plan([role], state, vault_data, host)[0]
        command = team_plan.offer_command(role, host)
        command[-1:-1] = ["--agent", AGENT]
        steps.append({
            "id": f"local-bot:{spec.name}", "status": "done" if entry["exists"] else "todo", "who": "bot",
            "command": shlex.join(command),
            "note": "" if entry["exists"] else t("Pick the model {model} on the card.", model=spec.opencode_model),
        })
    return steps
