"""Checks for the canonical instructions and AGENTS.md bootstrap hygiene.

Ported from the "Canonical instructions" and "Canonical bootstrap hygiene"
sections of the release's bash doctor. Every CLI derives its own
instructions from ONE canonical file (`instructions/AGENTS.md`); these
checks verify that each CLI's pointer still targets it, and that the
bootstrap itself stays within its size budgets and doesn't point to notes
that have vanished. The per-harness read limits live in
`instruction_limits_checks.py`: one component each, so a change to either
stays readable.
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from nexgen_core.guard_instructions import claude_pointer_path, is_engine_pointer
from nexgen_core.i18n import t
from nexgen_core.paths import canonical_instructions
from nexgen_core.report import CheckOutcome, Severity

#: Size budget (bytes) for the canonical AGENTS.md bootstrap, beyond which
#: task-specific content should move into a load-on-demand note.
#: Overridable for installations with different conventions.
BOOTSTRAP_MAX_BYTES = int(os.environ.get("NEXGEN_BOOTSTRAP_MAX_BYTES", "40000"))

#: Size budget (bytes) for each detail note loaded on demand (the *.md
#: files under the Vault's 03-INFRA root).
NOTE_MAX_BYTES = int(os.environ.get("NEXGEN_NOTE_MAX_BYTES", "16000"))

_POINTER_RE = re.compile(r"`([^`]+\.md)`")


def check_canonical_instructions_present(vault_data: Path) -> CheckOutcome:
    """The canonical instructions file must exist: it is the single source
    every CLI derives its own instructions from."""
    canon = canonical_instructions(vault_data)
    if not canon.is_file():
        return CheckOutcome(
            id="instructions.canonical_present",
            severity=Severity.BROKEN,
            message=t("The canonical instructions file does not exist ({canon}).", canon=canon),
            action=t("Restore 03-INFRA/agent-universal-layer/instructions/AGENTS.md from the Vault."),
        )
    return CheckOutcome(
        id="instructions.canonical_present",
        severity=Severity.OK,
        message=t("Canonical instructions file AGENTS.md present"),
    )


def check_claude_pointer(vault_data: Path, home: Path) -> CheckOutcome:
    """`~/.claude/CLAUDE.md` must let Claude Code reach the canonical file.

    The check mirrors the guard, because that path is documented user scope where people keep
    their own instructions (Claude Code's `#` shortcut appends to it): the engine's pointer is
    accepted, a dotfiles-managed symlink is accepted when the file behind it names the
    canonical file (the guard writes through it), and a file that is neither is the person's
    own, reported as a warning with no "replace it" remedy -- the guard leaves that file alone
    on purpose, so a remedy written from here would destroy text the engine refused to touch.
    A link that resolves to the canonical file itself is broken instead: writing through it
    would overwrite the instructions, so the guard replaces the link.
    """
    canon = canonical_instructions(vault_data)
    claude_file = claude_pointer_path(home)

    if not claude_file.exists() and not claude_file.is_symlink():
        return CheckOutcome(
            id="instructions.claude_pointer",
            severity=Severity.BROKEN,
            message=t(
                "~/.claude/CLAUDE.md is missing: Claude Code reads no instructions ({claude_file}).",
                claude_file=claude_file,
            ),
            action=t("Run 'nexgen sync' to write the pointer to {canon}.", canon=canon),
        )
    try:
        content = claude_file.read_text(encoding="utf-8")
    except OSError as exc:
        return CheckOutcome(
            id="instructions.claude_pointer",
            severity=Severity.UNDETERMINED,
            message=t("Could not read ~/.claude/CLAUDE.md: {error}", error=exc),
        )
    return _claude_pointer_verdict(claude_file, content, canon)


def _claude_pointer_verdict(claude_file: Path, content: str, canon: Path) -> CheckOutcome:
    """What the file at Claude's user-scope path is, as the guard would treat it."""
    check_id = "instructions.claude_pointer"
    if str(canon) in content:
        return CheckOutcome(
            id=check_id,
            severity=Severity.OK,
            message=t("~/.claude/CLAUDE.md correctly points to the canonical AGENTS.md file"),
        )
    if claude_file.is_symlink():
        return CheckOutcome(
            id=check_id,
            severity=Severity.BROKEN,
            message=t(
                "~/.claude/CLAUDE.md is a symlink that does not name the canonical AGENTS.md file.",
            ),
            action=t("Run 'nexgen sync' to put the pointer at that path."),
        )
    if is_engine_pointer(content):
        return CheckOutcome(
            id=check_id,
            severity=Severity.BROKEN,
            message=t("The pointer in ~/.claude/CLAUDE.md names a path that is not the canonical AGENTS.md."),
            action=t("Run 'nexgen sync' to refresh the pointer."),
        )
    return CheckOutcome(
        id=check_id,
        severity=Severity.WARN,
        message=t(
            "~/.claude/CLAUDE.md holds your own instructions, so Claude Code reads those instead of "
            "the canonical AGENTS.md. The engine leaves that file alone."
        ),
        action=t(
            "Decide which one Claude Code should read: move your own lines elsewhere and let "
            "'nexgen sync' write the pointer to {canon}, or keep this file and accept that "
            "Claude Code does not load the canonical rules.",
            canon=canon,
        ),
    )


def _pointer_outcome(cli_name: str, id_: str, pointer_file: Path, canon: Path, *, installed: bool) -> CheckOutcome | None:
    """A CLI->canonical pointer: OK if aligned, BROKEN if present but
    diverging or if the CLI is installed and the pointer is missing
    entirely. A CLI that was never installed is not a failure: it has no
    code path that will ever create this file, so it isn't reported at
    all."""
    if pointer_file.exists() or pointer_file.is_symlink():
        try:
            aligned = canon.is_file() and pointer_file.resolve() == canon.resolve()
        except OSError:
            aligned = False
        if not aligned and canon.is_file() and pointer_file.is_file() and not pointer_file.is_symlink():
            # Windows without symlink privileges: the guard leaves an identical copy
            # instead. Demanding a symlink here kept the doctor red on those machines
            # for good, and the remedy rewrote the same copy.
            aligned = pointer_file.read_bytes() == canon.read_bytes()
        if aligned:
            return CheckOutcome(id=id_, severity=Severity.OK, message=t("{cli_name} points to the canonical AGENTS.md file", cli_name=cli_name))
        return CheckOutcome(
            id=id_,
            severity=Severity.BROKEN,
            message=t(
                "{cli_name}'s instructions ({pointer_file}) do not point to the canonical AGENTS.md file.",
                cli_name=cli_name, pointer_file=pointer_file,
            ),
            action=t("Run 'nexgen sync' to recreate the pointer."),
        )
    if installed:
        return CheckOutcome(
            id=id_,
            severity=Severity.BROKEN,
            message=t(
                "{cli_name} is installed but doesn't have the pointer to the canonical instructions yet ({pointer_file}).",
                cli_name=cli_name, pointer_file=pointer_file,
            ),
            action=t("Run 'nexgen sync' to generate the pointer."),
        )
    return None


def check_cli_instruction_pointers(vault_data: Path, home: Path) -> list[CheckOutcome]:
    """Codex and Antigravity pointers to the canonical AGENTS.md file, and OpenClaw's block in its workspaces."""
    canon = canonical_instructions(vault_data)
    targets = (
        ("Codex", "instructions.codex_pointer", home / ".codex" / "AGENTS.md", "codex"),
        ("Antigravity", "instructions.antigravity_pointer", home / ".gemini" / "config" / "AGENTS.md", "agy"),
    )
    outcomes: list[CheckOutcome] = []
    for cli_name, id_, pointer_file, binary in targets:
        outcome = _pointer_outcome(cli_name, id_, pointer_file, canon, installed=shutil.which(binary) is not None)
        if outcome is not None:
            outcomes.append(outcome)
    from nexgen_core.openclaw_instructions import check_openclaw_instructions

    openclaw = check_openclaw_instructions(vault_data, home)
    return outcomes if openclaw is None else [*outcomes, openclaw]


def check_opencode_instructions(vault_data: Path, home: Path) -> CheckOutcome | None:
    """OpenCode V2's GLOBAL scope file must point at the canonical AGENTS.md.

    The V2 config schema accepts an `instructions` array but does not
    resolve its files (official docs, verified 2026-09-22), so checking
    that array -- what this check did until v2.2.0 -- was a false green.
    What the model actually receives is `~/.config/opencode/AGENTS.md`,
    which the guard symlinks at the canonical bootstrap.

    A real file (not a symlink) is the private identity layer's
    derivative: never "fixed" here, only reported. If it names the
    canonical path it is a pointer and counts as aligned; otherwise it is
    a warning, because replacing persona with a pointer is a human call,
    not a guard call. OpenCode never launched (no scope file, no config,
    no binary) is not a failure and isn't reported.
    """
    from nexgen_core.paths import canonical_instructions, opencode_agents_file

    canon = canonical_instructions(vault_data)
    scope = opencode_agents_file(home)
    installed = shutil.which("opencode") is not None or (home / ".opencode" / "bin" / "opencode").is_file()

    if scope.is_symlink():
        return _check_opencode_symlink(scope, canon)
    if scope.is_file():
        try:
            content = scope.read_text(encoding="utf-8")
        except OSError as exc:
            return CheckOutcome(
                id="instructions.opencode_pointer",
                severity=Severity.UNDETERMINED,
                message=t("Could not read OpenCode's global AGENTS.md scope file: {error}", error=exc),
            )
        if str(canon) in content:
            return CheckOutcome(
                id="instructions.opencode_pointer",
                severity=Severity.OK,
                message=t("OpenCode's global AGENTS.md scope file references the canonical bootstrap"),
            )
        return CheckOutcome(
            id="instructions.opencode_pointer",
            severity=Severity.WARN,
            message=t(
                "OpenCode's global AGENTS.md is a real file, not the canonical pointer "
                "(private derivative?). V2 loads this file, not the 'instructions' array."
            ),
            action=t("Verify it references the canonical bootstrap, or restore the pointer with 'nexgen sync'."),
        )
    if installed:
        return CheckOutcome(
            id="instructions.opencode_pointer",
            severity=Severity.BROKEN,
            message=t("OpenCode is installed but its global AGENTS.md scope file is missing ({scope}).", scope=scope),
            action=t("Run 'nexgen sync' to generate it."),
        )
    return None



def _check_opencode_symlink(scope: Path, canon: Path) -> CheckOutcome:
    try:
        aligned = canon.is_file() and scope.resolve() == canon.resolve()
    except OSError:
        aligned = False
    if aligned:
        return CheckOutcome(
            id="instructions.opencode_pointer",
            severity=Severity.OK,
            message=t("OpenCode V2 loads the canonical AGENTS.md scope file"),
        )
    return CheckOutcome(
        id="instructions.opencode_pointer",
        severity=Severity.BROKEN,
        message=t("OpenCode's global AGENTS.md scope file points elsewhere ({scope}).", scope=scope),
        action=t("Run 'nexgen sync' to restore it to canonical."),
    )

def check_bootstrap_size_budget(vault_data: Path) -> CheckOutcome | None:
    """The AGENTS.md bootstrap must stay within its own size budget. If the
    canonical file is missing, that's already reported elsewhere."""
    canon = canonical_instructions(vault_data)
    if not canon.is_file():
        return None

    size = canon.stat().st_size
    if size > BOOTSTRAP_MAX_BYTES:
        return CheckOutcome(
            id="instructions.bootstrap_size_budget",
            severity=Severity.BROKEN,
            message=t(
                "The AGENTS.md bootstrap is {size} bytes, over the {budget} budget.",
                size=size, budget=BOOTSTRAP_MAX_BYTES,
            ),
            action=t("Move task-specific content into a load-on-demand note, pulled in only when needed."),
        )
    return CheckOutcome(
        id="instructions.bootstrap_size_budget",
        severity=Severity.OK,
        message=t(
            "AGENTS.md bootstrap within budget ({size}/{budget} bytes)",
            size=size, budget=BOOTSTRAP_MAX_BYTES,
        ),
    )


def check_bootstrap_notes_size(vault_data: Path) -> CheckOutcome | None:
    """The detail notes loaded on demand (03-INFRA/*.md) must stay within
    their own size budget."""
    canon = canonical_instructions(vault_data)
    if not canon.is_file():
        return None

    notes_dir = vault_data / "03-INFRA"
    if not notes_dir.is_dir():
        return None

    oversized = [
        f"{note.name} ({note.stat().st_size}b)"
        for note in sorted(notes_dir.glob("*.md"))
        if note.stat().st_size > NOTE_MAX_BYTES
    ]
    if oversized:
        return CheckOutcome(
            id="instructions.bootstrap_notes_size",
            severity=Severity.WARN,
            message=t(
                "Detail note(s) over the {budget}-byte budget: {notes}.",
                budget=NOTE_MAX_BYTES, notes=", ".join(oversized),
            ),
            action=t("Consider splitting the note into smaller sections loaded on demand."),
        )
    return CheckOutcome(
        id="instructions.bootstrap_notes_size",
        severity=Severity.OK,
        message=t("Detail notes within the {budget}-byte budget", budget=NOTE_MAX_BYTES),
    )


def check_bootstrap_pointer_integrity(vault_data: Path) -> CheckOutcome | None:
    """Every load-on-demand pointer cited in backticks in the bootstrap
    (`03-INFRA/...md`, `99-INDEX/...md`, etc.) must resolve to a file that
    exists under the Vault. The valid roots are derived from the Vault's
    own filesystem, not a hardcoded list."""
    canon = canonical_instructions(vault_data)
    if not canon.is_file():
        return None

    try:
        content = canon.read_text(encoding="utf-8")
    except OSError as exc:
        return CheckOutcome(
            id="instructions.bootstrap_pointer_integrity",
            severity=Severity.UNDETERMINED,
            message=t("Could not read the AGENTS.md bootstrap: {error}", error=exc),
        )

    top_dirs = {p.name for p in vault_data.iterdir() if p.is_dir() and not p.name.startswith(".")}

    missing: list[str] = []
    checked = 0
    for ref in _POINTER_RE.findall(content):
        if "<" in ref or ">" in ref:
            continue
        first_segment = ref.split("/", 1)[0]
        if first_segment not in top_dirs:
            continue
        checked += 1
        if not (vault_data / ref).is_file():
            missing.append(ref)

    if checked == 0:
        return CheckOutcome(
            id="instructions.bootstrap_pointer_integrity",
            severity=Severity.OK,
            message=t("No load-on-demand pointers to check in the bootstrap"),
        )
    if missing:
        return CheckOutcome(
            id="instructions.bootstrap_pointer_integrity",
            severity=Severity.BROKEN,
            message=t(
                "Load-on-demand pointer(s) in the bootstrap that don't resolve to an existing file: {pointers}.",
                pointers=", ".join(missing),
            ),
            action=t("Fix or remove the references to renamed/removed notes in AGENTS.md."),
        )
    return CheckOutcome(
        id="instructions.bootstrap_pointer_integrity",
        severity=Severity.OK,
        message=t("All {checked} load-on-demand pointers in the bootstrap resolve correctly", checked=checked),
    )
