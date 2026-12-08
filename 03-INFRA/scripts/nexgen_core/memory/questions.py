"""The questions a person is asked about the memory: few, in plain words.

One job: ask at the keyboard and give back the same options a program would pass, so one
checker (`choice.from_args`) serves both. Every question goes through `keyboard`: with
nobody there the answer is empty and the default applies. Nothing here writes.
"""
from __future__ import annotations

import argparse

from nexgen_core import keyboard
from nexgen_core.i18n import t
from nexgen_core.memory import choice


def _answer(prompt: str, options: str) -> str:
    try:
        return keyboard.ask(f"  {prompt} [{options}]: ").strip()
    except (EOFError, KeyboardInterrupt):  # nexgen: allow reason="nobody at the terminal means the default answer"
        return ""


def _ask_company(args: argparse.Namespace) -> None:
    if args.memory_role is None:
        args.memory_role = _answer(t("Its role in the company? (for example office, sales; Enter to skip)"), "-") or None
    if args.spaces is None:
        args.spaces = _answer(
            t("Everybody gets the common memory. Other spaces to create? For example: {examples}",
              examples=", ".join(choice.EXAMPLE_SPACES)), t("comma separated; Enter for none")) or None


def ask(args: argparse.Namespace) -> argparse.Namespace:
    """The options, completed with what the person answers. An option already given is not asked."""
    if args.audience is None:
        answer = _answer(t("Is this memory just for you, or for a company or a group?"), t("Enter=just me / c=company")).lower()
        args.audience = choice.COMPANY_AUDIENCE if answer.startswith(("c", "a", "g")) else choice.ME
    if args.memory is None and args.server_url is None:
        company = args.audience == choice.COMPANY_AUDIENCE
        options = (t("1=a server you already have / 2=you are preparing it now") if company else
                   t("Enter=on this computer / 2=a server you already have / 3=you are preparing a server now"))
        answer = _answer(t("Where does the memory live?"), options)
        if company:
            args.memory = choice.PREPARING if answer == "2" else choice.ON_SERVER
        else:
            args.memory = {"2": choice.ON_SERVER, "3": choice.PREPARING}.get(answer, choice.HERE)
    if args.memory == choice.ON_SERVER and not args.server_url:
        args.server_url = _answer(t("The address of the server?"), "https://HOST/mcp") or None
    if args.audience == choice.COMPANY_AUDIENCE:
        _ask_company(args)
    return args


def confirm(question: str, *, default: bool) -> bool:
    answer = _answer(question, "Y / n" if default else "y / N").lower()
    if not answer:
        return default
    return answer.startswith(("y", "s"))
