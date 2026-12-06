"""The doctor's verdict on the file a DSH session reads before anything else.

nexgen: one-job reason="one runtime's instruction pointer: whether DSH loads the canonical AGENTS.md, plus the two rules that make it different from the others, a symlink that is never copied and a real file that is the person's"
One job: report whether DeepSeek Harness loads the canonical `AGENTS.md` from
`$DSH_HOME/AGENTS.md`, the first file of its user-global chain
(`@deepseek-ai/dsh-agent-instructions`, verified on the shipped app 44.7.0).

It sits beside `instructions_checks.py` instead of inside it because that module
is at its split ceiling, and because the DSH rules are the only ones that are not
a pointer file the engine owns: the sync links there and never copies, so a
regular file at the path is the person's own user-global instructions, reported
as a warning rather than a fault to "fix".

The installed signal is `DshRuntime`'s and not a PATH lookup: the Windows
installer never puts `dsh` on the PATH, so a lookup alone called the app absent on
every machine it ships to and its pointer was never checked there.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.paths import canonical_instructions, dsh_agents_file
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.runtimes.dsh import DshRuntime

#: The check's id: the doctor, its tests and the report name the same finding.
CHECK_ID = "instructions.dsh_pointer"


def check_dsh_instructions(vault_data: Path, home: Path) -> CheckOutcome | None:
    """Whether a DSH session starts from the canonical bootstrap, or why it does not.

    A machine without the harness is not reported: it reads nothing, and the
    engine writes no `~/.dsh` there. Installed and missing is broken, because the
    sync is what creates the link. A symlink that names something else is broken
    too: the harness follows whatever it points at, so a link left behind on a
    moved Vault is exactly the drift this check exists for. A regular file is the
    person's own user-global instructions, and stays a warning: replacing it would
    destroy lines the engine never wrote, or the private identity layer's copy.
    """
    canon = canonical_instructions(vault_data)
    target = dsh_agents_file(home)
    if target.exists() or target.is_symlink():
        if not target.is_symlink():
            return CheckOutcome(
                id=CHECK_ID,
                severity=Severity.WARN,
                message=t(
                    "{cli_name}'s user-global instructions ({pointer_file}) are a real file, so {cli_name} reads "
                    "those instead of the canonical AGENTS.md. The engine leaves it alone.",
                    cli_name="DeepSeek Harness", pointer_file=target,
                ),
                action=t(
                    "Move your own lines elsewhere and let 'agent-sync apply' link {canon}, or keep this file "
                    "and accept that {cli_name} does not load the canonical rules.",
                    cli_name="DeepSeek Harness", canon=canon,
                ),
            )
        try:
            aligned = canon.is_file() and target.resolve() == canon.resolve()
        except OSError:  # nexgen: allow reason="a link loop or a vanished parent is not the canonical file; the repair below is the same"
            aligned = False
        if aligned:
            return CheckOutcome(
                id=CHECK_ID,
                severity=Severity.OK,
                message=t("DeepSeek Harness reads the canonical AGENTS.md"),
            )
        return CheckOutcome(
            id=CHECK_ID,
            severity=Severity.BROKEN,
            message=t(
                "DeepSeek Harness's user-global instructions ({pointer_file}) do not point to the canonical "
                "AGENTS.md file.",
                pointer_file=target,
            ),
            action=t("Run 'agent-sync apply' to recreate the pointer."),
        )
    if not DshRuntime().is_installed(home):
        return None
    return CheckOutcome(
        id=CHECK_ID,
        severity=Severity.BROKEN,
        message=t(
            "DeepSeek Harness is installed but its user-global instructions are missing ({pointer_file}).",
            pointer_file=target,
        ),
        action=t("Run 'agent-sync apply' to generate the pointer."),
    )
