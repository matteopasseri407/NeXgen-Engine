"""The form of the memory of this computer and what it still lacks. Reads only.

One job: answer the same question for `nexgen doctor`, `nexgen plan` and
`nexgen memory status`, so the three never disagree. Names only, never a value.
"""
from __future__ import annotations

import socket
from dataclasses import dataclass, field
from pathlib import Path

from nexgen_core.deposit_env import read_deposit
from nexgen_core.i18n import t
from nexgen_core.memory import local, machine_env, record, summary


#: What gives a computer with no memory one, asking nothing.
SETUP_COMMAND = "nexgen init --memory local --yes"


@dataclass
class Status:
    memory: record.Memory
    #: `(what is missing, the command or step that adds it)`
    missing: list[tuple[str, str]] = field(default_factory=list)

    def line(self) -> str:
        """The one line a person reads."""
        head = t("Memory: {form}.", form=summary.form_name(self.memory.form))
        if self.memory.form == record.NONE:
            return head + " " + t("Set it up with: {command}", command=SETUP_COMMAND)
        if not self.missing:
            return head + " " + t("Complete.")
        return head + " " + t("To complete it: {steps}",
                              steps="; ".join(f"{what} ({how})" for what, how in self.missing))

    def as_dict(self) -> dict:
        return {
            "form": self.memory.form, "recorded": self.memory.recorded, "pending": self.memory.pending,
            "computer": self.memory.computer, "role": self.memory.role, "spaces": list(self.memory.spaces),
            "complete": self.memory.form != record.NONE and not self.missing,
            "missing": [{"what": what, "how": how} for what, how in self.missing],
        }


def _missing_here(memory: record.Memory, vault: Path, engine: Path, home: Path | None) -> list[tuple[str, str]]:
    missing: list[tuple[str, str]] = []
    if not (vault / ".git").exists():
        missing.append((t("the notes folder is not a Git repository"), f'git -C "{vault}" init'))
    if not (engine / "deploy" / "vault-mcp" / "src").is_dir():
        missing.append((t("the notes server is not part of this installation"), "nexgen update"))
    if not local.connected(home):
        missing.append((t("the assistants are not connected to it"), "nexgen init --memory local"))
    if memory.pending:
        missing.append((t("the server is not connected yet"), "nexgen init --memory server --server-url ADDRESS"))
    return missing


def _token_stored(home: Path | None) -> bool:
    return bool(read_deposit().get(record.TOKEN_VARIABLE)) or machine_env.visible(record.TOKEN_VARIABLE, home)


def _missing_server(home: Path | None) -> list[tuple[str, str]]:
    missing: list[tuple[str, str]] = []
    if not machine_env.visible(record.URL_VARIABLE, home):
        missing.append((t("the server address {name}", name=record.URL_VARIABLE),
                        "nexgen init --memory server --server-url ADDRESS"))
    if not _token_stored(home):
        missing.append((t("this computer's token {name}", name=record.TOKEN_VARIABLE), summary.TOKEN_COMMAND))
    return missing


def _missing_company(memory: record.Memory, vault: Path) -> list[tuple[str, str]]:
    if memory.form != record.COMPANY:
        return []
    from nexgen_core.memory import company

    return company.missing(vault, memory.computer or socket.gethostname(), memory.role)


def read(vault: Path, engine: Path, home: Path | None = None) -> Status:
    memory = record.current(home)
    if memory.form == record.MINIMAL:
        return Status(memory, _missing_here(memory, Path(vault), Path(engine), home))
    if memory.form in (record.SERVER, record.COMPANY):
        return Status(memory, _missing_server(home) + _missing_company(memory, Path(vault)))
    return Status(memory)
