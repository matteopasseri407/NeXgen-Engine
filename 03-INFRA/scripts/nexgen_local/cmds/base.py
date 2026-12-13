"""Shared CLI helpers: config resolution and the version string. Single owner."""
from __future__ import annotations

def version_str() -> str:
    from ..version import engine_version

    return engine_version()
