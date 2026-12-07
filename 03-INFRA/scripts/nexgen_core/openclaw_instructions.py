"""OpenClaw's instructions: one managed block in each agent workspace's `AGENTS.md`.

One job: keep the delimited pointer block the engine owns at the top of the `AGENTS.md` OpenClaw loads from each
agent's working directory, and say whether it is there. OpenClaw has no pointer file of its own, and that file is
the person's: only the delimiters and the text between them are ever written, everything outside is theirs and is
never touched. The guard writes it and the doctor reads it, so both ask this module for the same bytes.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.action_notes import WARN
from nexgen_core.files import atomic_write_text, backup_file, symlink_write_target
from nexgen_core.i18n import t
from nexgen_core.mcp_render import load_json_object
from nexgen_core.paths import openclaw_config
from nexgen_core.report import CheckOutcome, Severity

#: Delimiters of the block the engine owns. Everything inside is regenerated from the canonical file's path.
BLOCK_BEGIN = "<!-- nexgen:instructions:begin -->"
BLOCK_END = "<!-- nexgen:instructions:end -->"


def instruction_block(canon: Path) -> str:
    """The managed block: a pointer to the canonical file, nothing duplicated.

    OpenClaw loads the workspace `AGENTS.md` at every session and truncates it (`agents.defaults.bootstrapMaxChars`),
    which is why this block goes at the top of the file instead of the end.
    """
    return "\n".join((
        BLOCK_BEGIN,
        "# NeXgen Engine instructions",
        "",
        "Canonical instructions live at:",
        str(canon),
        "",
        "At session start, read and follow that file before acting: it is the single",
        "source, and copying its content here would only let the two drift apart.",
        "Everything outside this block belongs to you and is never rewritten by the engine.",
        BLOCK_END,
    ))


def _line_ending(sample: str) -> str:
    return "\r\n" if "\r\n" in sample else "\n"


def block_state(text: str, block: str) -> str:
    """How the block sits in `text`: ok, missing, different, or broken.

    A file with only one of the two markers is "broken" (a person edited inside the block, or a write was cut
    short): guessing where the block starts or ends there could delete their text, so the caller leaves it.
    """
    block = block.replace("\n", _line_ending(text))
    begin, end = text.find(BLOCK_BEGIN), text.find(BLOCK_END)
    if begin < 0 and end < 0:
        return "missing"
    if begin < 0 or end < 0 or end < begin:
        return "broken"
    if text[begin:end + len(BLOCK_END)] != block:
        return "different"
    return "ok" if begin == 0 else "different"


def with_block(text: str, block: str) -> str:
    """`text` with the block on top and the person's text untouched; a block found elsewhere is moved, not copied."""
    sep = _line_ending(text)
    block = block.replace("\n", sep)
    begin, end = text.find(BLOCK_BEGIN), text.find(BLOCK_END)
    if 0 <= begin < end:
        rest = text[:begin] + text[end + len(BLOCK_END):]
        tail = rest[begin:]
        if tail.startswith("\r\n"):
            rest = rest[:begin] + rest[begin + 2:]
        elif tail.startswith("\n"):
            rest = rest[:begin] + rest[begin + 1:]
        return f"{block}{sep}{rest}"
    return f"{block}{sep}{text}"


def _path(value: str, home: Path, base: Path) -> Path:
    """A path from OpenClaw's own config; `~` is expanded against `home`, not the environment's."""
    if value == "~":
        return home
    if value.startswith(("~/", "~\\")):
        return home / value[2:]
    candidate = Path(value)
    return candidate if candidate.is_absolute() else base / candidate


def workspaces(config_path: Path, home: Path) -> list[Path]:
    """Every agent workspace the OpenClaw config resolves, deduplicated.

    The rule is OpenClaw's own (`resolveAgentWorkspaceDir`): `agents.entries.<id>.workspace` when an agent pins
    one; otherwise the default agent gets `agents.defaults.workspace`, or `<state dir>/workspace` when that key is
    absent; every other agent gets `<agents.defaults.workspace>/<id>`, or `<state dir>/workspace-<id>` when no
    default is declared. An unreadable config yields nothing: the MCP checks already name the file.
    """
    try:
        data = load_json_object(config_path)
    except ValueError:  # nexgen: allow reason="a corrupt config has no workspaces to align; the MCP checks report it"
        return []
    agents = data.get("agents") if isinstance(data.get("agents"), dict) else {}
    defaults = agents.get("defaults") if isinstance(agents.get("defaults"), dict) else {}
    entries = agents.get("entries") if isinstance(agents.get("entries"), dict) else {}
    declared = defaults.get("workspace")
    pinned = isinstance(declared, str) and bool(declared.strip())
    state_dir = config_path.parent
    default = _path(declared, home, state_dir) if pinned else state_dir / "workspace"
    system = defaults.get("systemAgent")
    recorded = system.get("agentId") if isinstance(system, dict) else None
    owner = recorded.strip() if isinstance(recorded, str) and recorded.strip() else ("main" if "main" in entries else None)
    found: dict[Path, None] = {}
    for agent_id, agent in entries.items() or [(None, None)]:
        value = agent.get("workspace") if isinstance(agent, dict) else None
        if isinstance(value, str) and value.strip():
            found[_path(value, home, state_dir)] = None
        elif agent_id is None or owner is None or str(agent_id) == owner:
            found[default] = None
        else:
            found[default / str(agent_id) if pinned else state_dir / f"workspace-{agent_id}"] = None
    return list(found)


def _read(target: Path) -> tuple[str, OSError | None]:
    """The workspace `AGENTS.md` as it is, line endings included, or why not."""
    try:
        if not target.is_file():
            return "", None
        with target.open("r", encoding="utf-8", newline="") as handle:
            return handle.read(), None
    except OSError as exc:
        return "", exc


def align_instructions(runner) -> list[str]:
    """Puts the managed block on top of every workspace's `AGENTS.md`, when it is missing or different."""
    config = openclaw_config(runner.home)
    canon = runner.vault_data / "03-INFRA" / "agent-universal-layer" / "instructions" / "AGENTS.md"
    if not config.is_file() or not canon.is_file():
        return []  # OpenClaw was never set up here, or nothing to point at: nothing is written
    block = instruction_block(canon)
    actions = [_align_workspace(workspace, block, canon) for workspace in workspaces(config, runner.home)]
    return [action for action in actions if action]


def _align_workspace(workspace: Path, block: str, canon: Path) -> str | None:
    """One workspace: the block in place and a backup first, or why not. A missing folder is not created."""
    target = workspace / "AGENTS.md"
    if not workspace.is_dir():
        return None
    existing, error = _read(target)
    if error is not None:
        return WARN + t("OpenClaw instructions at {path} left untouched ({error})", path=target, error=error)
    state = block_state(existing, block)
    if state == "ok":
        return None
    if state == "broken":
        return WARN + t(
            "OpenClaw instructions at {path}: the managed block's markers are incomplete, left untouched", path=target,
        )
    if target.is_file():
        try:
            backup_file(target, tag="instructions")
        except OSError as exc:
            return WARN + t(
                "OpenClaw instructions at {path} left untouched: safety backup failed ({error})", path=target, error=exc,
            )
    atomic_write_text(symlink_write_target(target, keep=canon), with_block(existing, block), newline="")
    return t("OpenClaw instructions aligned in {path}", path=target)


def check_openclaw_instructions(vault_data: Path, home: Path) -> CheckOutcome | None:
    """OpenClaw reads the `AGENTS.md` of each agent's workspace: the pointer block must be on top of each one."""
    from nexgen_core.paths import canonical_instructions

    config = openclaw_config(home)
    canon = canonical_instructions(vault_data)
    if not config.is_file() or not canon.is_file():
        return None  # never set up here, or the missing canonical file is reported elsewhere
    block = instruction_block(canon)
    owners = workspaces(config, home)
    unaligned: list[str] = []
    absent: list[str] = []
    for workspace in owners:
        target = workspace / "AGENTS.md"
        if not workspace.is_dir():
            absent.append(str(workspace))
            continue
        text, error = _read(target)
        if error is not None:
            return CheckOutcome(
                id="instructions.openclaw_block", severity=Severity.UNDETERMINED,
                message=t("Could not read OpenClaw's instructions at {path}: {error}", path=target, error=error),
            )
        state = block_state(text, block)
        if state != "ok":
            unaligned.append(f"{target} ({state})")
    if unaligned:
        return CheckOutcome(
            id="instructions.openclaw_block", severity=Severity.WARN,
            message=t(
                "OpenClaw's AGENTS.md is not aligned in {count} workspace(s): {paths}.",
                count=len(unaligned), paths=", ".join(unaligned),
            ),
            action=t("Run 'nexgen sync' to rewrite the managed block; the text outside it is yours and is never touched."),
            detail=t("Workspace folders OpenClaw declares but don't exist yet: {paths}", paths=", ".join(absent))
            if absent else None,
        )
    if absent:
        return CheckOutcome(
            id="instructions.openclaw_block", severity=Severity.WARN,
            message=t("OpenClaw declares workspace folder(s) that don't exist yet: {paths}.", paths=", ".join(absent)),
            action=t("Open OpenClaw once on each agent: it creates the folder, and the next 'nexgen sync' adds the block."),
        )
    return CheckOutcome(
        id="instructions.openclaw_block", severity=Severity.OK,
        message=t("OpenClaw reads the canonical AGENTS.md from {count} agent workspace(s)", count=len(owners)),
    )
