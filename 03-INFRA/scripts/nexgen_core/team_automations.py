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
    steps = [("", name, _command(name, automation, bot, [automation.precheck, gate], model), note)]
    if reserve:
        twin = f"{name} (reserve)"
        check = _quota_check(agent, missing=True)
        note = waiting
        if not note and name in have and twin not in have:
            note = t("'{name}' already exists: add this check to it if it has none: {check}", name=name, check=gate)
        steps.append((":reserve", twin, _command(twin, automation, bot, [automation.precheck, check],
                                                ["--agent", reserve.agent, "--model", reserve.model]), note))
    return steps


def _kind(name: str, prompt: str) -> str:
    """The two recurring machine jobs, identified by their purpose rather than their display name."""
    text = f"{name} {prompt}".casefold()
    if "clean" in text or "cleanup" in text:
        return "cleanup"
    if "health" in text or "doctor" in text:
        return "health"
    return ""


def _bot_name(item: dict) -> str:
    """The bot label Orca attached to a listed automation, across its known JSON shapes."""
    bot = item.get("bot") or item.get("botName") or item.get("bot_name") or ""
    return str(bot.get("name") or bot.get("id") or "") if isinstance(bot, dict) else str(bot)


def _equivalent(automation: Automation, bot: str, listed: list[dict]) -> bool:
    """Whether Orca already has this named job, or the same job for this bot/schedule."""
    wanted_kind = _kind(automation.name, automation.asks)
    for item in listed:
        name = str(item.get("name") or "")
        prompt = str(item.get("prompt") or item.get("asks") or "")
        same_kind = bool(wanted_kind and _kind(name, prompt) == wanted_kind)
        same_bot = _bot_name(item).casefold() == bot.casefold()
        same_trigger = str(item.get("trigger") or item.get("when") or "") == automation.when
        if name.casefold().endswith(f": {automation.name}".casefold()) or (same_kind and (same_bot or same_trigger)):
            return True
    return False


def _same_work(automation: Automation, bot: str, listed: list[dict]) -> bool:
    """Whether another label already describes the same recurring job for this bot or schedule."""
    wanted_kind = _kind(automation.name, automation.asks)
    return any(wanted_kind and _kind(str(item.get("name") or ""),
                                      str(item.get("prompt") or item.get("asks") or "")) == wanted_kind
               and (_bot_name(item).casefold() == bot.casefold()
                    or str(item.get("trigger") or item.get("when") or "") == automation.when)
               for item in listed)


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
            if _equivalent(automation, bot, listed):
                have.add(name)
            if automation.reserve and _same_work(automation, bot, listed):
                have.add(f"{name} (reserve)")
            waiting = t("Needs the {bot} bot to exist first.", bot=bot) if entry["exists"] is not True else ""
            for suffix, full, command, note in _steps_of(automation, role, name, bot, waiting, have, state, models, limits):
                steps.append({"id": f"automation:{role.id}:{slug(automation.name)}{suffix}",
                              "status": "done" if full in have else "todo", "who": "bot",
                              "command": command, "note": note})
    return steps
