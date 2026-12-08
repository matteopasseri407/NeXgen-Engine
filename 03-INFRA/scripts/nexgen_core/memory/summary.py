"""What a choice is going to do, and what it leaves to a person: words only.

One job: turn a `Choice` and the current form into the "here is what I will do" lines and
the open steps (`id`, `who`, `command`, `note`) a person or a bot reads. Nothing here writes.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.memory import choice as choices
from nexgen_core.memory import record
from nexgen_core.memory.choice import Choice

#: What the shipped server answers on through an SSH tunnel (`03-INFRA/deploy/README.md`).
TUNNEL_URL = "http://127.0.0.1:8081/mcp"
SERVER_COMMANDS = (
    "git clone https://github.com/matteopasseri407/NeXgen-Engine.git && "
    "bash NeXgen-Engine/03-INFRA/deploy/bootstrap-vps.sh"
)
#: The file that opens the common space's write door for 15 minutes (`single-door-hook.sh`).
COMMON_DOOR = "/opt/knowledge-vault.git/nexgen-allow-push"
TOKEN_COMMAND = f"nexgen secret set {record.TOKEN_VARIABLE} --this-host"


def form_name(form: str) -> str:
    return {
        record.MINIMAL: t("minimal, on this computer"), record.SERVER: t("with a server"),
        record.COMPANY: t("company"), record.NONE: t("not set up"),
    }[form]


def form_of(choice: Choice) -> str:
    if choice.where != choices.ON_SERVER:
        return record.MINIMAL
    return record.COMPANY if choice.company else record.SERVER


def describe(choice: Choice, current: record.Memory, vault: Path) -> list[str]:
    """The lines shown before anything is written."""
    lines: list[str] = []
    if choice.where == choices.HERE:
        lines.append(t("The memory stays on this computer, in {vault}: every assistant writes into it. "
                       "No server and no Docker.", vault=vault))
    elif choice.where == choices.PREPARING:
        lines.append(t("Until your server is ready the memory stays on this computer, in {vault}.", vault=vault))
    else:
        lines.append(t("The memory lives on the server {url}. Its address goes into the variable {name}.",
                       url=choice.url, name=record.URL_VARIABLE))
        lines.append(t("The token is typed by you at this keyboard: this installation never asks for it."))
    if choice.company:
        lines.append(t("This computer is '{computer}' (role: {role}). Memory spaces: {spaces}.",
                       computer=choice.computer, role=choice.role or t("none"),
                       spaces=", ".join((choices.COMMON_SPACE, *choice.spaces))))
    if current.form == record.MINIMAL and choice.where == choices.ON_SERVER:
        lines.append(t("Your notes stay on this computer too: they become the content of the common space "
                       "once you push them to the server."))
    if current.form in (record.SERVER, record.COMPANY) and choice.where != choices.ON_SERVER:
        lines.append(t("This computer stops using the server {url}. Nothing on the server is touched.",
                       url=current.url or t("whose address is already set")))
    return lines


def _step(step_id: str, who: str, command: str, note: str) -> dict[str, str]:
    return {"id": step_id, "who": who, "command": command, "note": note}


def _move_notes(vault: Path) -> list[dict[str, str]]:
    return [
        _step("move-notes", "person",
              f'git -C "{vault}" remote add memory-server USER@SERVER:/opt/knowledge-vault.git && '
              f'git -C "{vault}" push memory-server HEAD:main',
              t("Only while the server's memory is still empty: your notes become the common space. "
                "Never force the push.")),
        _step("follow-server", "bot", "nexgen config authoritative_remote memory-server",
              t("After the push: this computer takes the server's copy as the true one.")),
    ]


def _first_notes(choice: Choice, current: record.Memory, vault: Path) -> list[dict[str, str]]:
    """The first notes of a company computer: the common space refuses them until a person opens its door."""
    if current.form == record.MINIMAL:
        send, *after = _move_notes(vault)
    else:
        send, after = _step("first-notes", "person", "nexgen vault push",
                            t("Within 15 minutes, only if this computer holds notes the server does not have; "
                              "otherwise skip these three steps.")), []
    if not choice.company:
        return [send, *after] if current.form == record.MINIMAL else []
    if current.form in (record.SERVER, record.COMPANY):
        return []
    return [
        _step("open-door", "person", f"touch {COMMON_DOOR}",
              t("On the server: the common space refuses a computer's first notes. This opens it for 15 minutes.")),
        send,
        _step("close-door", "person", f"rm {COMMON_DOOR}", t("On the server, right after the push.")),
        *after,
    ]


def steps(choice: Choice, current: record.Memory, vault: Path) -> list[dict[str, str]]:
    """What is still open once the choice has been applied, in order."""
    if choice.where == choices.PREPARING:
        again = "nexgen init --memory server --server-url " + TUNNEL_URL
        return [
            _step("prepare-server", "person", SERVER_COMMANDS,
                  t("Run it on the server, then open the tunnel from this computer: "
                    "ssh -L 127.0.0.1:8081:127.0.0.1:8081 USER@SERVER -N")),
            _step("connect-server", "bot", again, t("When the server answers, run this on each computer.")),
        ]
    if choice.where != choices.ON_SERVER:
        return []
    open_steps = [_step("memory-token", "person", TOKEN_COMMAND,
                        t("Type this computer's token for the server. It needs the 'age' program."))]
    return open_steps + _first_notes(choice, current, vault)
