"""The contract between the supervision engine and a harness it can drive.

One job: say what a harness must be able to do for each step the engine performs,
and make every operation a harness does not have a declared absence instead of a
guess. The engine asks the adapter; an adapter that cannot do something raises
`Unsupported`, and the verb says so in words rather than pretending the step
happened. Nothing here starts a process: the adapters next door build command
lines, read stores and write profiles, and the engine keeps the launch policy.
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from ..supervision_state import SupervisionError


class AdapterError(SupervisionError):
    """The harness is missing, its store is unreadable, or a step cannot be prepared."""


class Unsupported(AdapterError):
    """This harness does not have this operation, and the adapter says so instead of faking it."""

    def __init__(self, harness: str, operation: str, why: str = "") -> None:
        detail = f" ({why})" if why else ""
        super().__init__(f"l'harness {harness} non sa {operation}{detail}")
        self.harness = harness
        self.operation = operation


#: The operations the engine can ask of an adapter, in the order the verbs use them.
OPERATIONS = (
    "open_tab", "headless", "find_session", "send_turn", "live_state", "cost", "tokens",
    "write_permissions", "resume", "scout", "dispose_location", "session_model",
    "last_turn", "mcp",
)


@dataclass(frozen=True)
class Capabilities:
    """What one harness can really do, declared once and printed where it matters.

    A `False` is not a bug to work around: it is the truth about that harness, and
    the engine answers "non lo so fare" instead of inventing a session id, a cost
    or a permission profile. `deny_push` says how a push is stopped, because an
    adapter that cannot deny it must not claim it did. `window` says whether the
    work shows up in a terminal window of the engine: a harness with its own
    visible sessions answers no, and the engine starts the turn instead of a tab.
    `headless` says the harness can open the unit's first session as a one-shot
    turn with no terminal at all, which is how `sup run` starts work by default.
    """

    open_tab: bool = True
    #: Whether the first session can be opened as a one-shot turn, with no window.
    headless: bool = False
    #: Whether opening work means a window of the engine, or a session inside the harness.
    window: bool = True
    find_session: bool = False
    send_turn: bool = False
    live_state: bool = False
    cost: bool = False
    tokens: bool = False
    write_permissions: bool = False
    resume: bool = False
    scout: bool = False
    dispose_location: bool = False
    session_model: bool = False
    last_turn: bool = False
    mcp: bool = False
    deny_push: str = ""
    limits: str = ""

    def has(self, operation: str) -> bool:
        """Whether this harness declares the operation."""
        return bool(getattr(self, operation, False))

    def missing(self) -> tuple[str, ...]:
        """Every operation this harness does not have, named for the owner."""
        return tuple(name for name in OPERATIONS if not self.has(name))

    def line(self) -> str:
        """One line for a report: what is there, and what is declared absent."""
        missing = self.missing()
        absent = ", ".join(missing) if missing else "niente"
        push = self.deny_push or "nessuna regola"
        limit = f" · limite: {self.limits}" if self.limits else ""
        return f"sa: {', '.join(name for name in OPERATIONS if self.has(name))} · manca: {absent} · push: {push}{limit}"


@dataclass(frozen=True)
class SessionRef:
    """A session and the folder it was born in, the two facts the engine reuses it by."""

    id: str
    folder: str = ""
    title: str = ""
    created_ms: int = 0

    def as_dict(self) -> dict:
        """The shape the older callers and the journal already read."""
        return {
            "id": self.id, "directory": self.folder, "title": self.title,
            "created": self.created_ms,
        }


class Adapter:
    """The methods the engine calls; every one a harness lacks raises `Unsupported`."""

    name = "?"
    label = "?"
    executable = "?"
    capabilities = Capabilities()
    session_id_pattern = re.compile(r".+")
    session_id_description = "identificativo di sessione valido"

    def validate_session(self, session_id: str) -> str:
        """The session id in this harness's declared format, or a refusal before it is used."""
        token = (session_id or "").strip()
        if not self.session_id_pattern.fullmatch(token):
            raise AdapterError(
                f"identificativo di sessione non valido: {session_id!r} "
                f"(atteso {self.session_id_description})"
            )
        return token

    def require(self, operation: str, why: str = "") -> None:
        """Refuse before anything is opened when this harness does not have the operation."""
        if not self.capabilities.has(operation):
            raise Unsupported(self.name, operation, why)

    def tab_argv(self, executable: str, folder: Path, prompt: str, *, session: str = "",
                 model: str = "") -> list[str]:
        """The command that opens a visible tab on this folder, with the prompt as a pointer.

        `model` is the model the owner asked for on this run. A harness whose tab
        takes one states it on the command line; one that chooses its model from
        its own configuration ignores it, and the caller reads the argv back to
        report whether it was applied instead of assuming it was.
        """
        raise Unsupported(self.name, "open_tab")

    def send_argv(self, executable: str, session: str, prompt: str, *, model: str = "") -> list[str]:
        """The command that puts one turn into an existing session without opening a tab."""
        raise Unsupported(self.name, "send_turn")

    def headless_argv(self, executable: str, folder: Path, prompt: str, *, session: str = "",
                      model: str = "") -> list[str]:
        """The one-shot command that opens the unit's first session with no window at all.

        `session` is the id `new_session_id` chose, for a harness that takes one;
        a harness that picks its own id gets an empty string and says which one it
        opened through `find_session`.
        """
        raise Unsupported(self.name, "headless")

    def locate(self) -> str:
        """This harness's CLI on this machine, or an empty string when it is not installed."""
        return shutil.which(self.executable) or ""

    def turn_env(self, model: str = "") -> dict[str, str]:
        """Variables a turn on this model needs on top of the caller's environment; most need none."""
        return {}

    def resume_argv(self, executable: str, session: str, folder: Path, prompt: str = "") -> list[str]:
        """The command that opens a visible tab on the session the task already has."""
        raise Unsupported(self.name, "resume")

    def find_session(self, folder: Path, since_ms: int, **kwargs):
        """The session opened in this folder at or after `since_ms`, or None."""
        raise Unsupported(self.name, "find_session")

    def write_profile(self, task_id: str, folder: Path, *, model: str = "",
                      mcp: list[str] | tuple[str, ...] | None = None) -> None:
        """Put the executor's permission profile in the copy before its tab opens."""
        raise Unsupported(self.name, "write_permissions")

    def prepare_mcp(self, task_id: str, folder: Path,
                    mcp: list[str] | tuple[str, ...] | None = None) -> None:
        """Fix, before any turn, the MCP servers this unit's worker will see: the assigned ones only.

        A harness that honours the assignment elsewhere (OpenCode, in the project
        profile `write_profile` writes) declares `mcp` and has nothing to do here.
        One that cannot limit its servers at all stops the unit: starting it would
        hand the worker every server of the owner's global configuration.
        """
        if self.capabilities.has("mcp"):
            return None
        from ..supervision_mcp import McpAssignmentError

        raise McpAssignmentError(
            f"{self.label} non sa limitare i server MCP di un worker: l'unità partirebbe con tutti "
            "quelli della configurazione globale, quindi non parte (assegnala a un altro harness)"
        )

    def mcp_argv(self, argv: list[str], folder: Path) -> list[str]:
        """`argv` with whatever this harness needs to see only the unit's servers."""
        return list(argv)

    def mcp_env(self, folder: Path) -> dict[str, str]:
        """Environment the unit's turns need for the same purpose; most harnesses need none."""
        return {}

    def check_folder(self, folder: Path) -> None:
        """Refuse a copy this harness cannot work in, before anything is started.

        Most harnesses take the folder as an argument, so there is nothing to
        check. A harness whose work always runs in a workspace the owner
        configured overrides this and names the mismatch here, where no process
        has started and nothing has been recorded.
        """
        return None

    def turn_log(self, session: str) -> Path | None:
        """Where this harness's own per-turn envelope is written, when it writes one.

        The engine redirects the turn's standard output here so a turn that ends
        on its own leaves its numbers behind. A harness whose cost is read from
        its store returns None and nothing is redirected.
        """
        return None

    def close_session(self, session: str) -> str:
        """Close the work this harness opened for a session; empty when there is nothing to close.

        A window is closed by the window layer. A harness that keeps its own
        session open closes it here instead, and returns the one line the owner
        reads; a refusal is that line, never an exception, because the work is
        already done when this runs.
        """
        return ""

    def measure(self, session: str):
        """What the session cost and how it is doing, children included."""
        raise Unsupported(self.name, "cost")

    def session_model(self, session: str) -> str:
        """The model tag this session runs on, when the harness reports one."""
        raise Unsupported(self.name, "session_model")

    def last_turn(self, session: str):
        """How the session's last turn closed, for the failed-delivery check."""
        raise Unsupported(self.name, "last_turn")

    def scout_argv(self, executable: str, prompt: str) -> list[str]:
        """The command that runs one reconnaissance round, read-only where the harness can."""
        raise Unsupported(self.name, "scout")

    def dispose_location(self, folder: Path) -> tuple[bool, str]:
        """Free the harness's servers bound to this folder before the copy is removed."""
        raise Unsupported(self.name, "dispose_location")


def writable_roots(folder: Path) -> list[Path]:
    """The task folder and the checkout's git dir: a worktree keeps both outside the copy.

    The brief and the report live one level above the copy, and the objects of a
    worktree live in the checkout it was cut from. A harness that sandboxes the copy
    (Codex, dsh) refuses the brief and the commit without these roots.
    """
    roots = [folder.parent]
    marker = folder / ".git"
    try:
        text = marker.read_text(encoding="utf-8").strip()
    except OSError:  # nexgen: allow reason="una copia senza .git leggibile non aggiunge altre radici"
        return roots
    if not text.startswith("gitdir:"):
        return roots
    gitdir = Path(text.split(":", 1)[1].strip())
    if not gitdir.is_absolute():
        gitdir = (folder / gitdir).resolve()
    roots.append(gitdir)
    parts = gitdir.parts
    if "worktrees" in parts:
        roots.append(Path(*parts[:parts.index("worktrees")]))
    return roots


def normal_path(value: str | Path) -> str:
    """A folder as one comparable string, case and separators aside.

    Windows reports the same worktree as `C:\\x`, `c:/x` and `\\\\?\\C:\\x`; the
    engine compares them for session affinity, so all three must collapse.
    """
    text = str(value or "").replace("\\", "/")
    if text.startswith("//?/"):
        text = text[4:]
    return text.rstrip("/").casefold()
