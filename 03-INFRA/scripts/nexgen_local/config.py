"""Configuration for the optional local lane.

What is left of the lane after its model loop was retired: the roots it may
read, the caps a read obeys and where its audit log and uploads live. Nothing
in this module imports a framework, so the drive server works without one.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from nexgen_core.files import secure_artifact as secure_artifact
from nexgen_core.paths import resolve_home, resolve_vault_data

#: Parts that may never be read, whatever root is allowed.
EXCLUDED_PARTS = frozenset({"99-SECRETS", ".git", "node_modules", ".venv"})


def _lane_state_dir_impl() -> Path:
    return resolve_home() / ".local/state/nexgen/local-lane"


def lane_state_dir() -> Path:
    """Where the lane keeps its audit log, proposals and uploads.

    Under the engine's home (`NEXGEN_HOME` when set), the same place every other piece of engine state
    follows. These defaults used the process's real home, so a checkout run in a sandbox home beside a
    working installation wrote its proposals and audit trail into the working installation's lane.
    """
    return _lane_state_dir_impl()


def _default_engine_root_impl() -> Path:
    from nexgen_core.paths import resolve_engine_root

    return resolve_engine_root().resolve().parent


def default_engine_root() -> Path:
    """The engine repository this lane reads by default.

    Resolved through the canonical engine resolver, never inferred from this
    file's position: inside an installed package the old inference returned
    ``env/lib``, and a second resolver is exactly the divergence NeXgen
    already paid for once. The resolver names the clone's ``03-INFRA``
    folder; its parent is the repository.
    """
    return _default_engine_root_impl()


def _lane_config_from_env_impl(
    cls,
    *,
    vault: str | Path | None = None,
    repos: tuple[str | Path, ...] | None = None,
    audit: str | Path | None = None,
) -> "LaneConfig":
    # The one resolver: it also reads KNOWLEDGE_VAULT_PATH, which this lane ignored.
    vault_root = resolve_vault_data(None, Path(vault) if vault else None).resolve()
    if repos:
        repo_roots = tuple(Path(p).expanduser().resolve() for p in repos)
    else:
        engine = default_engine_root()
        repo_roots = (engine,) if engine.is_dir() else ()
    audit_path = Path(
        audit or os.environ.get("NEXGEN_LOCAL_AUDIT") or (lane_state_dir() / "audit.jsonl")
    ).expanduser().resolve()
    return cls(
        vault_root=vault_root,
        repo_roots=repo_roots,
        audit_path=audit_path,
    )


@dataclass(frozen=True)
class LaneConfig:
    """Everything the drive server needs to know about its world."""

    vault_root: Path
    repo_roots: tuple[Path, ...] = ()
    max_results: int = 5
    read_chars: int = 3000
    audit_path: Path = field(default_factory=lambda: lane_state_dir() / "audit.jsonl")
    uploads_dir: Path = field(default_factory=lambda: lane_state_dir() / "uploads")
    pdftotext_cmd: str = "pdftotext"
    excluded_parts: frozenset[str] = EXCLUDED_PARTS

    @classmethod
    def from_env(
        cls,
        *,
        vault: str | Path | None = None,
        repos: tuple[str | Path, ...] | None = None,
        audit: str | Path | None = None,
    ) -> "LaneConfig":
        return _lane_config_from_env_impl(
            cls,
            vault=vault,
            repos=repos,
            audit=audit,
        )
