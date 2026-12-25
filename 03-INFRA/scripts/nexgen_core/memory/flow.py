"""The memory part of one `nexgen init` run: decide, say what will happen, hand back the plan.

One job: choose between the options passed, the questions, the default and "leave it as it
is". It writes nothing: `apply.apply` does that, after the summary has been shown.

- a computer with no memory and no options: the memory stays here (the minimal form), whatever the profile in the
  Vault says: that travels between computers and survives an uninstall;
- a computer that has a form (or a server address) and no options: nothing changes, and the current form is said;
- options or answers: that form.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.memory import choice as choices
from nexgen_core.memory import questions, record, summary


@dataclass
class Plan:
    """The memory decision of one run. `choice` is None when the memory is left as it is."""

    current: record.Memory
    choice: choices.Choice | None = None
    lines: list[str] = field(default_factory=list)
    steps: list[dict[str, str]] = field(default_factory=list)

    @property
    def form(self) -> str:
        return summary.form_of(self.choice) if self.choice else self.current.form

    def as_dict(self) -> dict:
        return {"form": self.form, "current": self.current.form, "changes": self.choice is not None, "plan": self.lines}


def _carry_over(args: argparse.Namespace, current: record.Memory) -> None:
    """What was answered while the server was being prepared still holds when its address arrives."""
    if current.pending != record.COMPANY or args.audience == choices.ME:
        return
    args.audience = args.audience or choices.COMPANY_AUDIENCE
    args.computer_name = args.computer_name or current.computer or None
    args.memory_role = args.memory_role or current.role or None
    args.spaces = args.spaces or ",".join(current.spaces) or None


def _unchanged(current: record.Memory) -> Plan:
    line = t("Memory of this computer: {form}. Left as it is. To change it: nexgen init --memory "
             "local|server|new-server", form=summary.form_name(current.form))
    return Plan(current=current, lines=[line])


def _company_part(vault: Path, chosen: choices.Choice) -> tuple[list[dict[str, str]], list[str]]:
    """The steps of the company's spaces, or the line saying they come once the engine's libraries are there.

    The installer plans before it creates the environment: reading the spaces registry needs a library
    that may not exist yet, and the same plan is made again afterwards.
    """
    try:
        from nexgen_core.memory import company
    except ModuleNotFoundError as missing:
        if (missing.name or "").startswith("nexgen_core"):
            raise
        return [], [t("The company's spaces are worked out once the engine's libraries are installed.")]
    return company.steps(chosen, *company.preview(vault, chosen)), []


def unset(home: Path | None = None) -> bool:
    """Whether this computer has no memory yet: no record, and no server address either."""
    return record.current(home).form == record.NONE


def decide(args: argparse.Namespace, vault: Path, *, interactive: bool, home: Path | None = None) -> Plan:
    """The plan for this run. Raises `choice.ChoiceError` on options that cannot be applied."""
    current = record.current(home)
    installed = current.form != record.NONE
    if not choices.given(args):
        if installed and not interactive:
            return _unchanged(current)
        if installed:
            print("  " + t("Memory of this computer: {form}.", form=summary.form_name(current.form)))
            if not questions.confirm(t("Do you want to change it?"), default=False):
                return _unchanged(current)
    args = argparse.Namespace(**vars(args))
    _carry_over(args, current)
    if interactive:
        args = questions.ask(args)
    chosen = choices.from_args(args)
    steps = summary.steps(chosen, current, vault)
    lines = summary.describe(chosen, current, vault)
    if chosen.company:
        more_steps, more_lines = _company_part(vault, chosen)
        steps, lines = steps + more_steps, lines + more_lines
    return Plan(current=current, choice=chosen, lines=lines, steps=steps)
