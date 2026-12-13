"""State paths shared by the optional local-model commands."""
from __future__ import annotations

from pathlib import Path

from nexgen_core.paths import resolve_home


def _lane_state_dir_impl() -> Path:
    return resolve_home() / ".local/state/nexgen/local-lane"


def lane_state_dir() -> Path:
    """Where the lane keeps local-model state.

    Under the engine's home (`NEXGEN_HOME` when set), so a checkout run in a
    sandbox home cannot write into the working installation's lane.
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
