"""One bot per declared local model, proposed as a card like the rest of the team.

nexgen: one-job reason="turn each model this machine declares into the offer of its own bot"
One job: derive from the team's `local` role one role per declared model, with the rules that bot
must follow, and list the `orca bot create --offer` command of each as a step of `nexgen orca plan`.
It only reads: the bot exists when the person presses Create. A machine with no declaration gets none.
A Strata or Unsloth model gets one only when it declares `chat: opencode-adapter`: Orca runs a bot on one of
its fixed list of agents only, so OpenCode carries the chat, with the model pinned by `local_chat`.
"""
from __future__ import annotations

import shlex
from dataclasses import replace
from pathlib import Path

from nexgen_core import local_chat, team_plan
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home
from nexgen_core.team_roles import Role
from nexgen_local.models_config import OWN_PROGRAMS, ModelsConfigError, ModelSpec, load_models, models_file

#: The CLI the card proposes: the one the engine gives every declared llama.cpp model to.
AGENT = "opencode"


def _soul(spec: ModelSpec, shared: str) -> str:
    """What the model's bot is told, whatever the model: its own job, then the rules every bot shares."""
    return (
        f"You are the bot of the local model {spec.name}, which runs on this computer as `{spec.opencode_model}`. "
        "Before every job run `nexgen local status --json`: if `safe` is false, say what `problems` says and stop. "
        f"Then turn your model on with `nexgen local use {spec.name} --json`. If it is refused (exit code 3), say who "
        "holds the machine and until when: no `--force`, never start a model by hand.\n"
        f"{shared}"
    )


def _chat_soul(spec: ModelSpec) -> str:
    """An adapter bot has no tools, so it is told no job that needs one."""
    return (
        f"You are the chat of the model {spec.name}, which runs on this computer. You have no tools: you only talk. "
        "Secrets never go in chat."
    )


def model_role(template: Role, spec: ModelSpec, shared: str) -> Role:
    """The `local` role narrowed to one model."""
    if spec.chat:
        return replace(template, id=f"local-{spec.name}", name=local_chat.bot_name(spec),
                       purpose=f"Chats with the model {spec.name} on this computer; no tools.",
                       soul=_chat_soul(spec), automations=())
    return replace(template, id=f"local-{spec.name}", name=f"Local {spec.name}",
                   purpose=f"Works with the model {spec.name} on this computer, without spending the plans.",
                   soul=_soul(spec, shared), automations=())


def _declared() -> list[ModelSpec]:
    if not models_file().is_file():
        return []
    try:
        return load_models()
    except ModelsConfigError:  # nexgen: allow reason="the local-models step of the same plan reports a broken declaration"
        return []


def bot_steps(template: Role | None, state: team_plan.OrcaState, vault_data: Path, host: str,
              shared: str = "") -> list[dict]:
    """One step per declared model: done when its bot exists, else the card that proposes it.

    `shared` is the text every bot shares (`team_roles.load_common`), which the caller has already read.
    """
    if template is None:
        return []
    specs = [spec for spec in _declared() if spec.engine not in OWN_PROGRAMS or spec.chat]
    if not specs:
        return []
    steps = []
    for spec in specs:
        role = model_role(template, spec, shared)
        entry = team_plan.build_plan([role], state, vault_data, host)[0]
        command = team_plan.offer_command(role, host)
        command[-1:-1] = ["--agent", AGENT]
        steps.append({
            "id": f"local-bot:{spec.name}", "status": "done" if entry["exists"] else "todo", "who": "bot",
            "command": shlex.join(command),
            "note": "" if entry["exists"] else t("Pick the model {model} on the card.", model=spec.opencode_model),
        })
        if spec.chat:
            steps.append(_lock_step(spec))
    return steps


def _lock_step(spec: ModelSpec) -> dict:
    """Pin the bot to its model; Orca sends a new bot's first turn before this can be done."""
    done = local_chat.locked(resolve_home(), spec)
    return {
        "id": f"local-lock:{spec.name}", "status": "done" if done else "todo", "who": "bot", "command": "nexgen sync",
        "note": "" if done else t("Pins the bot to {model}. Write nothing private to it before this is done.",
                                  model=spec.opencode_model),
    }
