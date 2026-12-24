"""The automations of the roles that live here, as steps with the exact Orca command.

nexgen: one-job reason="build each role's automation commands: the precheck, the model of its tier and the reserve twin"
One job: from the roles, the plan's entries, Orca's own lists and the person's tier models, say which
`orca automations create` lines are missing. Nothing here writes.

A recurring round with a reserve is proposed twice, same schedule and same request: the main one behind
"has quota", the twin on the reserve model behind the opposite check. A round marked sensitive never has a
twin and never leaves the bot's own model: when that plan is out, the round is skipped. An agent Orca lists no
plan for gets neither check nor twin: the check would refuse its name and the round would never start.
"""
from __future__ import annotations

import functools
import re
import shlex
from collections.abc import Callable

from nexgen_core import orca_quota, team_models, team_plan
from nexgen_core.checks.orca_checks import _json
from nexgen_core.i18n import t
from nexgen_core.team_models import TierModel
from nexgen_core.team_roles import Automation, Role

#: Used only when no tier model is written: Orca lists model ids without prices, so the name of the cheapest
#: family is all there is to go by. An agent not named here keeps its bot's own model, and the step says so.
LIGHTEST_FAMILY = {"claude": "haiku", "codex": "luna"}
#: A precheck such as the doctor takes longer than Orca's default minute on a slow computer.
PRECHECK_SECONDS = 300


def _agent_of(state: team_plan.OrcaState, bot: str) -> str:
    agent = next((str(b.get("agent") or "") for b in state.bots or [] if str(b.get("name")) == bot), "")
    return agent if team_models.AGENT.fullmatch(agent) else ""


def _lightest_model(state: team_plan.OrcaState, agent: str) -> str:
    """The newest model of the cheapest family this agent offers, or nothing when that cannot be told."""
    family = LIGHTEST_FAMILY.get(agent)
    if not family or not state.binary:
        return ""
    result = _json(state.binary, "agent", "models", "--agent", agent, "--json")
    models = result.get("models") if result else None
    ids = [str(m.get("id")) for m in models or [] if isinstance(m, dict)]
    return next((model for model in ids if f"-{family}" in model), "")


def _quota_check(agent: str, missing: bool = False) -> str:
    return f"nexgen orca quota {agent}" + (" --missing" if missing else "")


def _command(name: str, automation: Automation, bot: str, checks: list[str], model: list[str]) -> str:
    precheck = " && ".join(c for c in checks if c)
    gate = ["--precheck", precheck, "--precheck-timeout", str(PRECHECK_SECONDS)] if precheck else []
    return shlex.join(["orca", "automations", "create", "--name", name, "--trigger", automation.when,
                       "--prompt", automation.asks, "--bot", bot, "--json", *gate, *model])


def _model_args(automation: Automation, chosen: TierModel | None, state: team_plan.OrcaState,
                agent: str) -> tuple[str, list[str], bool]:
    """The agent the round runs on, its model options, and whether a cheaper model was wanted but not found."""
    if automation.sensitive or not (automation.lightest or automation.reserve):
        return agent, [], False
    if chosen:
        return chosen.agent, ["--agent", chosen.agent, "--model", chosen.model], False
    if not automation.lightest:
        return agent, [], False
    model = _lightest_model(state, agent)
    return agent, ["--model", model] if model else [], not model


def _steps_of(automation: Automation, role: Role, name: str, bot: str, waiting: str, have: set[str],
              state: team_plan.OrcaState, models: dict[str, TierModel],
              limits: Callable[[], dict | None]) -> list[tuple[str, str, str, str]]:
    """`(suffix, name, command, note)` for the round and, when it has one, its reserve twin."""
    chosen = models.get("light" if automation.lightest else role.tier)
    agent, model, unknown = _model_args(automation, chosen, state, _agent_of(state, bot))
    reserve = chosen.reserve if chosen and automation.reserve and not automation.sensitive else None
    if reserve and reserve.agent == agent:  # the same plan runs out for both
        reserve = None
    wanted = bool(agent and (reserve or automation.sensitive))
    planless = wanted and not orca_quota.has_plan(limits(), agent)
    if planless:
        reserve = None
    gate = _quota_check(agent) if wanted and not planless else ""
    note = waiting
    if not note and planless:
        note = t("{agent} has no plan in Orca's list: no quota check, no reserve.", agent=agent)
    if not note and unknown and name not in have:
        note = t("No cheaper model could be told apart for this agent: it runs on the bot's own.")
    # Quota first: a check may act (the cleanup removes), so only the round that will run may run it.
    steps = [("", name, _command(name, automation, bot, [gate, automation.precheck], model), note)]
    if reserve:
        twin = f"{name} (reserve)"
        check = _quota_check(agent, missing=True)
        note = waiting
        if not note and name in have and twin not in have:
            note = t("'{name}' already exists: add this check to it if it has none: {check}", name=name, check=gate)
        steps.append((":reserve", twin, _command(twin, automation, bot, [check, automation.precheck],
                                                ["--agent", reserve.agent, "--model", reserve.model]), note))
    return steps


def _label_kind(text: str) -> str:
    text = text.casefold()
    if any(word in text for word in ("clean", "cleanup", "pulizia", "pulire", "riordino", "fine lavoro")):
        return "cleanup"
    if any(word in text for word in ("health", "doctor", "salute", "controllo di salute", "diagnostic")):
        return "health"
    return ""


def _command_kinds(*values: object) -> set[str]:
    """Stable purpose signals independent of the automation's language, name, schedule or agent."""
    text = " ".join(_string(value) for value in values).casefold()
    kinds = set()
    if re.search(r"\bnexgen\s+orca\s+clean(?=$|[\s;&|])", text):
        kinds.add("cleanup")
    if re.search(r"\bnexgen\s+doctor(?=$|[\s;&|])", text):
        kinds.add("health")
    return kinds


def _string(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(_string(item) for item in value.values())
    if isinstance(value, list):
        return " ".join(_string(item) for item in value)
    return ""


def _item_kind(item: dict) -> tuple[str, set[str]]:
    prompt = " ".join(_string(item[key]) for key in (
        "prompt", "asks", "instructions", "instruction", "task", "content") if item.get(key))
    precheck = " ".join(_string(item[key]) for key in (
        "precheck", "preCheck", "pre_check", "prechecks", "check") if item.get(key))
    command_kinds = _command_kinds(prompt, precheck)
    return (_label_kind(" ".join((str(item.get("name") or ""), prompt, precheck)))
            if not command_kinds else ""), command_kinds


def _bot_name(item: dict) -> str:
    """The bot label Orca attached to a listed automation, across its known JSON shapes."""
    bot = (item.get("bot") or item.get("botName") or item.get("bot_name") or
           item.get("botId") or item.get("bot_id") or "")
    return str(bot.get("name") or bot.get("id") or bot.get("botId") or bot.get("bot_id") or "") \
        if isinstance(bot, dict) else str(bot)


def _same_bot(item: dict, bot: str, state: team_plan.OrcaState) -> bool:
    listed = _bot_name(item).casefold()
    if listed == bot.casefold():
        return True
    target = next((b for b in state.bots or []
                   if str(b.get("name") or "").casefold() == bot.casefold()
                   or str(b.get("id") or "").casefold() == bot.casefold()), None)
    return bool(target and listed in {str(target.get("name") or "").casefold(),
                                      str(target.get("id") or "").casefold()})


def _equivalent(automation: Automation, bot: str, listed: list[dict], state: team_plan.OrcaState) -> bool:
    """Whether the same bot already runs the same command, independent of its presentation and agent."""
    wanted_kind = _kind(automation.name, automation.asks)
    for item in listed:
        same_bot = _same_bot(item, bot, state)
        _, command_kinds = _item_kind(item)
        if same_bot and wanted_kind and wanted_kind in command_kinds:
            return True
    return False


def _uncertain_match(automation: Automation, bot: str, listed: list[dict], state: team_plan.OrcaState) -> bool:
    """A same-bot, similarly named job without readable command details needs a person's review."""
    wanted_kind = _kind(automation.name, automation.asks)
    for item in listed:
        owner = _bot_name(item)
        if owner and not _same_bot(item, bot, state):
            continue
        item_kind, command_kinds = _item_kind(item)
        if wanted_kind and item_kind == wanted_kind and not command_kinds:
            return True
    return False


def _kind(name: str, prompt: str) -> str:
    command_kinds = _command_kinds(prompt)
    return next(iter(command_kinds)) if len(command_kinds) == 1 else _label_kind(f"{name} {prompt}")


def automation_steps(core: list[Role], entries: list[dict], state: team_plan.OrcaState, listed: list[dict],
                     models: dict[str, TierModel], slug) -> list[dict]:
    """One step per automation (two with a reserve) of each role that belongs on this computer."""
    steps = []
    have = {str(item.get("name")) for item in listed}
    limits = functools.cache(lambda: orca_quota.account_limits(state.binary))  # asked once, and only if needed
    for role, entry in zip(core, entries):
        if entry["placement"] != "here":
            continue
        for automation in role.automations:
            name = f"{entry['proposal']['name']}: {automation.name}"
            bot = (entry["adopted"] or entry.get("candidate") or entry["proposal"])["name"]
            equivalent = _equivalent(automation, bot, listed, state)
            if equivalent:
                # A completed row must not carry a command that still says
                # `create`: that looks like an invitation to duplicate it.
                steps.append({"id": f"automation:{role.id}:{slug(automation.name)}", "status": "done",
                              "who": "bot", "command": "",
                              "note": t("An equivalent automation is already present for {bot}.", bot=bot)})
                continue
            uncertain = _uncertain_match(automation, bot, listed, state)
            if automation.reserve and uncertain:
                have.add(f"{name} (reserve)")
            if uncertain:
                note = t("A similar automation already exists for {bot}, but its prompt or precheck is unclear. Review it before creating another.", bot=bot)
                steps.append({"id": f"automation:{role.id}:{slug(automation.name)}", "status": "todo",
                              "who": "person", "command": "orca automations list", "note": note})
                if automation.reserve:
                    steps.append({"id": f"automation:{role.id}:{slug(automation.name)}:reserve", "status": "todo",
                                  "who": "person", "command": "orca automations list", "note": note})
                continue
            waiting = t("Needs the {bot} bot to exist first.", bot=bot) if entry["exists"] is not True else ""
            for suffix, full, command, note in _steps_of(automation, role, name, bot, waiting, have, state, models, limits):
                steps.append({"id": f"automation:{role.id}:{slug(automation.name)}{suffix}",
                              "status": "done" if full in have else "todo", "who": "bot",
                              "command": command, "note": note})
    return steps
