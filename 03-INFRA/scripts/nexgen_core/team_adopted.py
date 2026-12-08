"""Which of Orca's existing bots cover a role on this machine, as a person said.

nexgen: one-job reason="record and read, in this machine's state, which Orca bot a person said covers which role, so an existing team is not proposed twice"
One job: keep the adoptions in a small file of this machine's state, and say
which Orca bot an adoption points at.

A team that already uses Orca has bots without the `[nexgen-role:...]` marker.
Adopting one writes only here: the bot is not touched and Orca's own files are
never read. The bot is known by the id `orca bot list --json` gives, so renaming
it keeps the adoption and deleting it ends its effect.
"""
from __future__ import annotations

import json
from pathlib import Path

from nexgen_core.errors import NexgenError
from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_state_dir


class AdoptionError(NexgenError, ValueError):
    """The file of adoptions cannot be trusted: going on without it would propose duplicate bots."""


def record_path(home: Path | None = None) -> Path:
    """Where this machine keeps its adoptions: machine-local state, never synced."""
    return resolve_state_dir(home) / "nexgen" / "team-adopted.json"


def load(home: Path | None = None) -> dict[str, dict[str, str]]:
    """`{role id: {"id": bot id, "name": bot name}}`; empty when nothing was ever adopted."""
    path = record_path(home)
    if not path.is_file():
        return {}
    try:
        roles = json.loads(path.read_text(encoding="utf-8"))["roles"]
        return {str(role): {"id": str(bot["id"]), "name": str(bot["name"])} for role, bot in roles.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise AdoptionError(t("The adopted bots in {path} cannot be read: fix or delete that file, then run 'nexgen team adopt' again.",
                              path=path)) from exc


def save(adopted: dict[str, dict[str, str]], home: Path | None = None) -> None:
    """Replace the record with these adoptions."""
    path = record_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps({"roles": adopted}, indent=2, ensure_ascii=False) + "\n")


def matching(bots: list[dict], wanted: str) -> list[dict]:
    """The bots `wanted` names: the one with that id, else every one with that name (any letter case)."""
    known = [b for b in bots if b.get("id")]
    by_id = [b for b in known if str(b["id"]) == wanted]
    return by_id or [b for b in known if str(b.get("name", "")).casefold() == wanted.casefold()]


def covering(entry: dict[str, str] | None, bots: list[dict] | None) -> dict[str, str] | None:
    """The adopted bot as Orca lists it now, or None when nothing was adopted or Orca no longer has it."""
    if entry is None:
        return None
    for bot in bots or []:
        if str(bot.get("id")) == entry["id"]:
            return {"id": entry["id"], "name": str(bot.get("name") or entry["name"])}
    return None
