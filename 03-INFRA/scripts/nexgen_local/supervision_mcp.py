"""The MCP servers a worker may see: the ones its supervisor named, and nothing else.

One job: turn a unit's `--mcp` assignment into what one harness needs to honour it,
and keep that answer beside the copy so every later turn of the unit gets the same
servers. A unit with no assignment gets no server at all: a worker that inherits
the owner's whole global list can read, write and call things nobody gave it.

Assigned names can come from two places: lazy servers declared in the Vault's MCP
manifest (served behind a single `lazy-mcp` stdio entry scoped via `LAZY_MCP_ONLY`),
or always-loaded servers declared in the harness's global configuration (excluding
`lazy-mcp` itself). Names are compared folded (case and `-`/`_` collapsed), and
`lazy-mcp` cannot be assigned directly without naming lazy servers.
"""
from __future__ import annotations

import copy
import hashlib
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from nexgen_core.config import ConfigError, load_mcp_manifest
from nexgen_core.files import secure_artifact
from nexgen_core.mcp_placement import GATEWAY, gateway_servers_for
from nexgen_core.paths import mcp_manifest

from .supervision_state import SupervisionError

#: The file prefix of the per-unit plan, beside the copy in the task folder.
PLAN_PREFIX = "62-mcp"

#: The gateway server name in the canonical manifest.
GATEWAY_NAME = GATEWAY

#: Error raised when a turn runs before its MCP plan or profile was prepared.
MISSING_PLAN_MESSAGE = "piano MCP dell'unità mancante: rilancia l'unità con sup"

#: Keys whose value is a credential or can carry one; never copied, never put on a command line.
_SECRET_KEY = re.compile(r"(token|secret|password|passwd|api[-_]?key|auth|cookie|credential)", re.I)

#: Authorization schemes whose literal token in a header is refused without `${VAR}`.
_AUTH_SCHEME = re.compile(r"^(bearer|basic|token)\s+", re.I)

#: Windows drive-letter prefix for path-valued credential pointers.
_DRIVE_PATH = re.compile(r"^[A-Za-z]:[\\/]")

#: Variable names that must never be copied into a project config (e.g. OpenCode `lazy-mcp`).
_ENV_SECRET_NAME = re.compile(r"(token|key|secret|password)", re.I)

#: Adapter name -> placement CLI name where the two spellings differ.
_PLACEMENT_CLI = {"agy": "antigravity", "local": "opencode"}


class McpAssignmentError(SupervisionError):
    """The unit's MCP assignment cannot be honoured by this harness, so nothing starts."""


@dataclass(frozen=True)
class Assignment:
    """Resolved MCP assignment for one unit and one harness."""

    direct: dict[str, dict]
    lazy: tuple[str, ...]
    gateway_name: str
    gateway_entry: dict | None
    extra_direct: tuple[str, ...] = ()


def fold(name: str) -> str:
    """The comparable form of a server name: `Vault_Library` and `vault-library` are one server."""
    return re.sub(r"[-_\s]+", "-", str(name or "").strip().lower())


def assigned(mcp) -> list[str]:
    """The names the supervisor gave the unit, cleaned and in order, duplicates dropped."""
    seen: dict[str, str] = {}
    for item in mcp or ():
        name = str(item or "").strip()
        if name and fold(name) not in seen:
            seen[fold(name)] = name
    return list(seen.values())


def manifest_lazy_servers(cli: str) -> list[str]:
    """Lazy servers declared in the Vault's MCP manifest for `cli`, in manifest spelling."""
    path = mcp_manifest()
    if not path.is_file():
        return []
    try:
        servers = dict(load_mcp_manifest(path).get("servers") or {})
    except ConfigError as exc:
        raise McpAssignmentError(f"manifest MCP non leggibile ({path}): {exc}") from exc
    try:
        from nexgen_core import mcp_trials

        servers = mcp_trials.overlay(servers)
    except Exception:  # nexgen: allow reason="un file di prove rotto non nasconde i server del manifest"
        pass
    allowed = gateway_servers_for(servers, _PLACEMENT_CLI.get(cli, cli))
    return [name for name in servers if name in allowed]


def _resolve_items(
    requested: list[str],
    always: dict[str, dict],
    lazy_names: list[str],
    extra_names: Iterable[str],
    harness: str,
) -> tuple[dict[str, dict], list[str], list[str]]:
    """Classify each requested server name into direct global, lazy manifest, or extra project."""
    lazy_by_fold = {fold(name): name for name in lazy_names}
    always_by_fold = {fold(name): name for name in always}
    extra_by_fold = {fold(name): name for name in extra_names if fold(name) != fold(GATEWAY_NAME)}
    chosen_direct: dict[str, dict] = {}
    chosen_lazy: list[str] = []
    chosen_extra: list[str] = []
    unknown: list[str] = []
    for name in requested:
        key = fold(name)
        if key in lazy_by_fold:
            chosen_lazy.append(lazy_by_fold[key])
        elif key in always_by_fold:
            real = always_by_fold[key]
            chosen_direct[real] = copy.deepcopy(always[real])
        elif key in extra_by_fold:
            chosen_extra.append(extra_by_fold[key])
        else:
            unknown.append(name)
    if unknown:
        all_names = sorted(set(always) | set(lazy_names) | set(extra_by_fold.values()))
        available = ", ".join(all_names) or "nessuno"
        raise McpAssignmentError(
            f"server MCP assegnato ma non dichiarato nella configurazione globale di {harness}: "
            f"{', '.join(unknown)} (disponibili: {available})"
        )
    return chosen_direct, chosen_lazy, chosen_extra


def resolve_assignment(
    mcp,
    declared: dict[str, dict],
    cli: str,
    harness: str,
    *,
    extra_names: Iterable[str] = (),
) -> Assignment:
    """Resolve `mcp` into always-loaded global servers and manifest lazy servers."""
    requested = assigned(mcp)
    for name in requested:
        if fold(name) == fold(GATEWAY_NAME):
            raise McpAssignmentError(
                f"{harness}: non puoi assegnare `{name}` direttamente perché aprirebbe tutto il "
                "catalogo; assegna i server lazy per nome"
            )
    gateway_key = next((k for k in declared if fold(k) == fold(GATEWAY_NAME)), "")
    always = {k: v for k, v in declared.items() if fold(k) != fold(GATEWAY_NAME)}
    lazy_names = manifest_lazy_servers(cli) if cli else []
    chosen_direct, chosen_lazy, chosen_extra = _resolve_items(
        requested, always, lazy_names, extra_names, harness,
    )
    if chosen_lazy and not gateway_key:
        raise McpAssignmentError(
            f"{harness}: assegnati server lazy ({', '.join(chosen_lazy)}), ma `{GATEWAY_NAME}` "
            "non è dichiarato nella configurazione globale"
        )
    gateway_entry = copy.deepcopy(declared[gateway_key]) if chosen_lazy else None
    return Assignment(
        direct=chosen_direct,
        lazy=tuple(chosen_lazy),
        gateway_name=gateway_key if chosen_lazy else "",
        gateway_entry=gateway_entry,
        extra_direct=tuple(chosen_extra),
    )


def resolve(mcp, declared: dict[str, dict], harness: str) -> dict[str, dict]:
    """The global definitions the unit asked for, keyed by the harness's own spelling."""
    return resolve_assignment(mcp, declared, "", harness).direct


def with_lazy_only(
    entry: dict,
    lazy_names: tuple[str, ...],
    *,
    env_key: str = "env",
    strip_secret_keys: bool = False,
) -> dict:
    """Copy a gateway entry and add `LAZY_MCP_ONLY` for the assigned lazy servers."""
    copied = copy.deepcopy(entry)
    raw_env = copied.get(env_key) if isinstance(copied.get(env_key), dict) else {}
    env = {
        str(k): v
        for k, v in raw_env.items()
        if not (strip_secret_keys and _ENV_SECRET_NAME.search(str(k)))
    }
    env["LAZY_MCP_ONLY"] = ",".join(lazy_names)
    copied[env_key] = env
    return copied


def _is_path(value: str) -> bool:
    """Whether a value names a file path rather than holding a literal secret."""
    text = value.strip()
    if _DRIVE_PATH.match(text):
        return True
    candidate = Path(text)
    if not candidate.is_absolute():
        return False
    try:
        return candidate.exists()
    except OSError:  # nexgen: allow reason="un valore con caratteri non validi come percorso non è un file su disco"
        return False


def refuse_literal_secrets(chosen: dict[str, dict], harness: str,
                           blocks: tuple[str, ...] = ("env", "headers")) -> None:
    """Stop when an assigned server carries a credential as a value instead of a `${VAR}` reference."""
    for name, entry in chosen.items():
        for block in blocks:
            inner = entry.get(block)
            if not isinstance(inner, dict):
                continue
            for key, value in inner.items():
                text = str(value)
                if _SECRET_KEY.search(str(key)) and "${" not in text and not _is_path(text):
                    raise McpAssignmentError(
                        f"il server MCP {name!r} di {harness} ha una credenziale scritta in chiaro "
                        f"({block}.{key}): spostala in una variabile d'ambiente e scrivi ${{NOME}}"
                    )
                scheme = _AUTH_SCHEME.match(text.strip()) if block == "headers" and "${" not in text else None
                if scheme:
                    raise McpAssignmentError(
                        f"il server MCP {name!r} di {harness} ha un'intestazione {scheme.group(1)} "
                        f"scritta in chiaro ({block}.{key}): spostala in una variabile d'ambiente e scrivi ${{NOME}}"
                    )


def plan_path(folder: Path, harness: str) -> Path:
    """Where one unit's resolved servers for one harness live: unique per copy path."""
    folder = Path(folder)
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in folder.name)[:80] or "unita"
    try:
        canonical = str(folder.resolve())
    except OSError:  # nexgen: allow reason="un percorso non risolvibile si identifica comunque dalla sua forma assoluta"
        canonical = os.path.abspath(str(folder))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:8]
    return folder.parent / f"{PLAN_PREFIX}-{harness}-{safe}-{digest}.json"


def secure(path: Path) -> None:
    """Keep a plan readable only by the owner, like every other artifact of the task."""
    secure_artifact(path.parent, path)
