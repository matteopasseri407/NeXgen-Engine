"""The answers about the memory: the same whether a person typed them or a program passed them.

One job: declare the command-line option of each question, and turn options into a checked
`Choice` (or say what is missing and which option to add). Nothing here writes or asks.
"""
from __future__ import annotations

import argparse
import re
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from nexgen_core.errors import NexgenError
from nexgen_core.i18n import t

HERE = "local"
ON_SERVER = "server"
PREPARING = "new-server"
WHERE = (HERE, ON_SERVER, PREPARING)
ME = "me"
COMPANY_AUDIENCE = "company"
COMMON_SPACE = "common"
#: Offered as examples, never created unless chosen.
EXAMPLE_SPACES = ("administration", "staff", "client-nda")
_NAME = re.compile(r"^[a-z][a-z0-9-]{0,40}$")  # the spaces registry's own rule
#: option name -> destination, in the order the questions are asked.
OPTIONS = {
    "--for": "audience", "--memory": "memory", "--server-url": "server_url",
    "--computer-name": "computer_name", "--company-role": "memory_role", "--spaces": "spaces",
}


class ChoiceError(NexgenError):
    """Answers that cannot be applied; `remedy` is what to pass instead."""

    def __init__(self, message: str, remedy: str) -> None:
        super().__init__(message)
        self.remedy = remedy


@dataclass(frozen=True)
class Choice:
    audience: str = ME
    where: str = HERE
    url: str = ""
    computer: str = ""
    role: str = ""
    spaces: tuple[str, ...] = ()

    @property
    def company(self) -> bool:
        return self.audience == COMPANY_AUDIENCE


def add_options(parser: argparse.ArgumentParser) -> None:
    """The one list of memory options, shared by `nexgen init` and the installer."""
    parser.add_argument("--for", dest="audience", choices=[ME, COMPANY_AUDIENCE], default=None,
                        help=t("Who the memory is for: only me, or a company or group"))
    parser.add_argument("--memory", choices=list(WHERE), default=None,
                        help=t("Where the memory lives: on this computer, on a server you have, or on one you are preparing"))
    parser.add_argument("--server-url", default=None, help=t("Address of the memory server (never put a token in it)"))
    parser.add_argument("--computer-name", default=None, help=t("Company only: this computer's hostname, as a check"))
    parser.add_argument("--company-role", dest="memory_role", default=None, help=t("Company only: the role of this computer"))
    parser.add_argument("--spaces", default=None,
                        help=t("Company only: other memory spaces to create, separated by commas"))


def forwarded(args: argparse.Namespace) -> list[str]:
    """The options a person passed, as the argument list another parser reads."""
    out: list[str] = []
    for option, dest in OPTIONS.items():
        value = getattr(args, dest, None)
        if value is not None:
            out += [option, value]
    return out


def given(args: argparse.Namespace) -> bool:
    """Whether anything about the memory was said on the command line."""
    return bool(forwarded(args))


def short_name(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def server_address(text: str) -> str:
    """A clean `http(s)://host[:port]/mcp`; refuses anything that could carry a secret."""
    parts = urlsplit(text.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ChoiceError(t("'{url}' is not a server address.", url=parts.hostname or "?"),
                          t("Pass --server-url like https://memory.example.com/mcp"))
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ChoiceError(t("The server address must not contain a password or a token."),
                          t("Pass the address only; the token is typed later with 'nexgen secret set'."))
    path = parts.path if parts.path.strip("/") else "/mcp"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def this_computer(named: str | None) -> str:
    """The name the spaces registry knows this computer by: its hostname, and no other."""
    host = socket.gethostname()
    if named and named.casefold() not in (host.casefold(), host.casefold().split(".")[0]):
        raise ChoiceError(t("The memory spaces know this computer as '{name}', its hostname.", name=host),
                          t("Leave out --computer-name, or pass {name}.", name=host))
    return host


def spaces_from(text: str) -> tuple[str, ...]:
    """The spaces to create besides the common one, which always exists."""
    names = [part.strip() for part in text.split(",") if part.strip()]
    bad = [n for n in names if not _NAME.match(n)]
    if bad:
        raise ChoiceError(t("'{name}' is not a valid space name.", name=bad[0]),
                          t("Use lower case letters, digits and '-', like administration."))
    return tuple(dict.fromkeys(n for n in names if n != COMMON_SPACE))


def _check_audience(choice: Choice, company_only: bool) -> None:
    if choice.company and choice.where == HERE:
        raise ChoiceError(t("A company memory needs a server: spaces and roles do not exist on one computer alone."),
                          t("Pass --memory server --server-url ADDRESS, or --memory new-server."))
    if company_only and not choice.company:
        raise ChoiceError(t("--computer-name, --company-role and --spaces are for a company memory."),
                          t("Add --for company, or remove those options."))


def from_args(args: argparse.Namespace) -> Choice:
    """The choice the options describe; what was not said takes its default."""
    audience = args.audience or ME
    where = args.memory or (ON_SERVER if args.server_url else HERE)
    url = server_address(args.server_url) if args.server_url else ""
    if where == ON_SERVER and not url:
        raise ChoiceError(t("A memory on a server needs its address."), t("Add --server-url https://HOST/mcp"))
    if where != ON_SERVER and url:
        raise ChoiceError(t("--server-url only goes with --memory server."), t("Remove --server-url or use --memory server."))
    computer, role, spaces = "", "", ()
    company_only = bool(args.computer_name or args.memory_role or args.spaces)
    if audience == COMPANY_AUDIENCE:
        computer = this_computer(args.computer_name)
        role = short_name(args.memory_role or "")
        spaces = spaces_from(args.spaces or "")
    choice = Choice(audience=audience, where=where, url=url, computer=computer, role=role, spaces=spaces)
    _check_audience(choice, company_only)
    return choice
