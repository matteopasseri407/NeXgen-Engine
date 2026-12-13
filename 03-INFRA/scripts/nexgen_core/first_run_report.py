# nexgen: one-job reason="say what the first run did and what a person does next, in order"
"""What `nexgen init` leaves for the person to do, in the order they do it.

The first run decides everything it can with sensible defaults. What remains is
short and has an order: fix what the doctor found, then set Orca up, then write
to the bot. A bot reading `nexgen init --json` gets the same list, each step
with the command that does it, so it never has to guess what comes next.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from nexgen_core.i18n import t


@dataclass
class Report:
    """What one run of `nexgen init` did, kept so `--json` can print it at the end."""

    ok: bool = False
    profile: str = ""
    services: str = ""
    assistants: list[str] = field(default_factory=list)
    done: list[dict] = field(default_factory=list)
    todo: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    #: True, but the install has one line to say that is not a problem.
    warnings: list[str] = field(default_factory=list)
    delegated: bool = False
    #: The memory decision of this run, and the error of options that cannot be applied.
    memory: dict = field(default_factory=dict)
    error: str = ""
    remedy: str = ""

    def did(self, step_id: str, ok: bool, label: str) -> None:
        self.done.append({"id": step_id, "ok": ok, "label": label})

    def as_dict(self) -> dict:
        body = {
            "ok": self.ok, "profile": self.profile, "services": self.services,
            "assistants": self.assistants, "done": self.done, "problems": self.problems,
            "warnings": self.warnings, "todo": self.todo,
        }
        if self.memory:
            body["memory"] = self.memory
        if self.error:
            body.update(error=self.error, remedy=self.remedy)
        return body


def _step(step_id: str, who: str, command: str, note: str) -> dict[str, str]:
    return {"id": step_id, "who": who, "command": command, "note": note}


def next_steps(
    *, profile: str, assistants: list[str], desktop_new: list[str], aligned: bool, problems: int, server_url: str = "",
) -> list[dict[str, str]]:
    """The steps still open, first to last. The last two are always the same."""
    steps: list[dict[str, str]] = []
    if not assistants:
        steps.append(_step(
            "install-assistant", "person", "",
            t("Install Claude Code, Codex, OpenCode or Antigravity, then run 'nexgen sync'."),
        ))
    if not aligned or problems:
        steps.append(_step(
            "doctor", "bot", "nexgen doctor",
            t("Lists what is still wrong and the command that fixes each thing."),
        ))
    if desktop_new:
        steps.append(_step(
            "absorb-desktop", "bot", "nexgen import --from claude-desktop --dry-run",
            t("The Claude Desktop app holds connectors the engine does not manage yet: look, then add them."),
        ))
    if profile == "MULTI":
        steps.append(_step(
            "other-computers", "person",
            f"nexgen init --memory server --server-url {server_url}" if server_url else "nexgen init --yes",
            t("On each other computer: install the engine, then run this command."),
        ))
    steps.append(_step(
        "orca-plan", "bot", "nexgen orca plan",
        t("Lists the steps that set Orca up here: the bot, the panel, the team."),
    ))
    steps.append(_step(
        "write-to-bot", "person", "",
        t("Write to your bot in Orca. It runs the rest."),
    ))
    return steps
