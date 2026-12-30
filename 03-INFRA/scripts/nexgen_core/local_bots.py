"""One bot per declared local model, proposed as a card like the rest of the team.

nexgen: one-job reason="turn each model this machine declares into the offer of its own bot"
One job: derive from the team's `local` role one role per declared model, with the rules that bot
must follow, and list the `orca bot create --offer` command of each as a step of `nexgen orca plan`.
It only reads: the bot exists when the person presses Create. A machine with no declaration gets none.
Models declared with `chat` under one bot name make one bot, not one each.
A Strata or Unsloth model gets one only when it declares `chat: opencode-adapter`: Orca runs a bot on one of
its fixed list of agents only, so OpenCode carries the chat, with the model pinned by `local_chat`.
"""
from __future__ import annotations

import shlex
import re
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


def _chat_soul(names: str) -> str:
    """An adapter bot has no tools, so it is told no job that needs one."""
    return (
        f"You are the chat of the model {names}, which runs on this computer. You have no tools: you only talk. "
        "Secrets never go in chat."
    )


def _same_bot(spec: ModelSpec, specs: list[ModelSpec]) -> list[ModelSpec]:
    """The adapter models that share this one's bot, itself included, in declaration order."""
    bot = local_chat.bot_name(spec).casefold()
    return [other for other in specs if other.chat and local_chat.bot_name(other).casefold() == bot]


def model_role(template: Role, spec: ModelSpec, shared: str, mates: tuple[ModelSpec, ...] = ()) -> Role:
    """The `local` role narrowed to one model, or to the models one chat bot holds."""
    if spec.chat:
        names = " or ".join(one.name for one in mates or (spec,))
        return replace(template, id=f"local-{spec.name}", name=local_chat.bot_name(spec),
                       purpose=f"Chats with the model {names} on this computer; no tools.",
                       soul=_chat_soul(names), automations=())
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


def declared_role_ids() -> set[str]:
    """The role ids of local model bots declared on this computer, for the adoption command."""
    return {f"local-{spec.name}" for spec in _declared() if spec.engine not in OWN_PROGRAMS or spec.chat}


def _named_model_candidate(spec: ModelSpec, specs: list[ModelSpec], state: team_plan.OrcaState | None) -> dict | None:
    """An existing bot whose identity names one unique, specific declared model."""
    if state is None or state.bots is None:
        return None
    bots = team_plan.bots_here(state.bots)
    if spec.bot:
        configured = spec.bot.casefold()
        matches = [bot for bot in bots if configured in {
            str(bot.get("name") or "").casefold(), str(bot.get("id") or "").casefold()}]
        return matches[0] if len(matches) == 1 else None
    tokens = set(re.findall(r"[a-z0-9]+", spec.name.casefold()))
    unique = {token for token in tokens if len(token) > 4
              and sum(token in re.findall(r"[a-z0-9]+", other.name.casefold()) for other in specs) == 1}
    matches = [bot for bot in bots if unique & _identity_tokens(bot)]
    return matches[0] if len(matches) == 1 else None


def _identity_tokens(bot: dict) -> set[str]:
    """The fields Orca lists that can identify the model behind an existing bot."""
    identity = " ".join(str(bot.get(key) or "") for key in (
        "name", "specialty", "purpose", "description", "instructions", "instruction", "does", "model"))
    return set(re.findall(r"[a-z0-9]+", identity.casefold()))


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
        mates = _same_bot(spec, specs) if spec.chat else []
        if mates and mates[0] is not spec:
            continue  # one card and one pin per bot, under its first model
        role = model_role(template, spec, shared, tuple(mates))
        entry = team_plan.build_plan([role], state, vault_data, host)[0]
        candidate = (_named_model_candidate(spec, specs, state) if spec.bot else
                     entry.get("candidate") or _named_model_candidate(spec, specs, state))
        if candidate:
            command = ["nexgen", "team", "adopt", "--bot", str(candidate.get("name") or candidate.get("id")),
                       "--role", role.id]
            status = "todo"
            note = t("This existing bot matches the declared role; adopt it instead of creating another.")
        else:
            command = team_plan.offer_command(role, host)
            command[-1:-1] = ["--agent", AGENT]
            status = "done" if entry["exists"] else "todo"
            note = "" if entry["exists"] else t("Pick the model {model} on the card.", model=spec.opencode_model)
        steps.append({
            "id": f"local-bot:{spec.name}", "status": status, "who": "bot",
            "command": shlex.join(command),
            "note": note,
        })
        if spec.chat:
            steps.append(_lock_step(spec, specs))
    return steps


def _lock_step(spec: ModelSpec, specs: list[ModelSpec]) -> dict:
    """Pin the bot to its model; Orca sends a new bot's first turn before this can be done."""
    done = local_chat.locked(resolve_home(), spec, specs)
    return {
        "id": f"local-lock:{spec.name}", "status": "done" if done else "todo", "who": "bot", "command": "nexgen sync",
        "note": "" if done else t("Pins the bot to {model}. Write nothing private to it before this is done.",
                                  model=spec.opencode_model),
    }
