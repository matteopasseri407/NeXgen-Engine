"""Which model each tier of the team runs on, as the person wrote it in `team-models.yaml`.

nexgen: one-job reason="read and check team-models.yaml, so no model name for a tier or its reserve lives in the code"
One job: turn the optional file beside the MCP manifest into one `TierModel` per tier, or raise naming what
is wrong. The role files stay neutral: they name a tier, and this file says what the tier is here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from nexgen_core.errors import NexgenError
from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest
from nexgen_core.team_roles import TIERS

FILE_NAME = "team-models.yaml"
#: Both values become arguments of an Orca command, and the agent also part of a command a shell runs.
AGENT = re.compile(r"[a-z0-9][a-z0-9-]*")
_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]*")


class ModelsError(NexgenError, ValueError):
    """`team-models.yaml` cannot be used."""


@dataclass(frozen=True)
class TierModel:
    agent: str
    model: str
    reserve: "TierModel | None" = None  #: what a recurring round runs on when `agent` is out of quota


def file_path(vault_data: Path) -> Path:
    return mcp_manifest(Path(vault_data)).with_name(FILE_NAME)


def _tier(raw: object, where: str, extra: tuple[str, ...] = ()) -> TierModel:
    allowed = ("agent", "model", *extra)
    if not isinstance(raw, dict) or set(raw) - set(allowed):
        raise ModelsError(t("{where}: only {allowed} are understood", where=where, allowed=", ".join(allowed)))
    agent, model = str(raw.get("agent") or ""), str(raw.get("model") or "")
    if not AGENT.fullmatch(agent) or not _MODEL.fullmatch(model):
        raise ModelsError(t("{where}: 'agent' and 'model' must each be one id, without spaces", where=where))
    reserve = _tier(raw["reserve"], f"{where}.reserve") if "reserve" in raw else None
    return TierModel(agent, model, reserve)


def load(vault_data: Path) -> dict[str, TierModel]:
    """`{tier: TierModel}`; empty when the person never wrote the file."""
    path = file_path(vault_data)
    if not path.is_file():
        return {}
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise ModelsError(t("{where}: not valid YAML ({reason})", where=FILE_NAME,
                            reason=str(exc).splitlines()[0])) from exc
    tiers = raw.get("tiers", {}) if isinstance(raw, dict) else None
    if not isinstance(tiers, dict) or set(tiers) - set(TIERS):
        raise ModelsError(t("{where}: only {allowed} are understood", where=f"{FILE_NAME}: tiers",
                            allowed=", ".join(TIERS)))
    return {name: _tier(value, f"tiers.{name}", ("reserve",)) for name, value in tiers.items()}
