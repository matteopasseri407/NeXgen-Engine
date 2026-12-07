"""The remedies of the two bootstrap rule checks: the line to add, and the command that takes the new core."""
from __future__ import annotations

import sys
from pathlib import Path

from nexgen_core.i18n import t


def add_the_lines(canon: Path, shipped_agents: Path, missing: list[str]) -> str:
    """The text to paste: for each missing rule, the line of the engine's core that carries its signature."""
    try:
        core = shipped_agents.read_text(encoding="utf-8").splitlines()
    except OSError:
        core = []
    lines = dict.fromkeys(next((line.strip() for line in core if sig in line), sig) for sig in missing)
    return t("Add to {path}: {lines}", path=canon, lines=" | ".join(lines))


def take_the_core(canon: Path, shipped: Path, vault_data: Path) -> str:
    """The one command that takes the engine's new core and keeps the person's own file beside it.

    The engine never rewrites the person's AGENTS.md, so the remedy is a copy they run: their file is
    saved as `AGENTS.before-core.md` first, then the engine's core and its rule list replace it, and
    their own lines go back in by hand. A manifest that does not declare the skills the core names
    gets one more sentence, because the core points at skills the machine would not have.
    """
    own_rules = canon.with_name("required-rules.txt")
    saved = canon.with_name("AGENTS.before-core.md")
    shipped_rules = shipped
    shipped_agents = shipped.with_name("AGENTS.md")
    if sys.platform == "win32":
        command = (
            f'Copy-Item "{canon}" "{saved}"; Copy-Item "{shipped_agents}" "{canon}"; '
            f'Copy-Item "{shipped_rules}" "{own_rules}"'
        )
    else:
        command = (
            f'cp "{canon}" "{saved}" && cp "{shipped_agents}" "{canon}" && cp "{shipped_rules}" "{own_rules}"'
        )
    action = t(
        "Take the engine's new core and keep your own file beside it: {command}  Then put your own lines "
        "from AGENTS.before-core.md back into AGENTS.md and run nexgen doctor. The engine never rewrites "
        "your file.",
        command=command,
    )
    manifest = vault_data / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml"
    core_skills = shipped.parent.parent / "skills" / "skills.manifest.yaml.example"
    try:
        missing = manifest.is_file() and core_skills.is_file() and "nexgen-working-style" not in manifest.read_text(
            encoding="utf-8"
        )
    except OSError:
        missing = False
    if missing:
        action += " " + t(
            "The core names skills your skills.manifest.yaml does not declare yet: run 'nexgen doctor --fix' to add "
            "them, then 'nexgen sync'."
        )
    return action
