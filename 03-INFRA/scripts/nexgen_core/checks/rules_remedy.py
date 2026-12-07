"""The remedy `bootstrap.rules_newer` prints: one command that takes the engine's new core."""
from __future__ import annotations

import sys
from pathlib import Path

from nexgen_core.i18n import t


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
            "The core names skills your skills.manifest.yaml does not declare yet: copy the nexgen-working-style, "
            "nexgen-orchestrate, nexgen-browser-and-web, nexgen-layer-sync, vault-write-rules and nexgen-secrets "
            "entries from skills.manifest.yaml.example, then run nexgen sync."
        )
    return action
