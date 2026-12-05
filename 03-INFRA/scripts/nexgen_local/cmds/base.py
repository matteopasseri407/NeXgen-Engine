"""Shared CLI helpers: config resolution and the version string. Single owner."""
from __future__ import annotations

import argparse
import sys

from ..config import LaneConfig


def version_str() -> str:
    from ..version import engine_version

    return engine_version()


def get_config(args: argparse.Namespace) -> LaneConfig:
    return LaneConfig.from_env(
        vault=getattr(args, "vault", None),
        repos=tuple(getattr(args, "repo", None) or []) or None,
        model=getattr(args, "model", None),
        audit=getattr(args, "audit", None),
        router_model=getattr(args, "router_model", None),
        answer_model=getattr(args, "answer_model", None),
    )


def command_config(args: argparse.Namespace) -> LaneConfig:
    """Adapt old facade overrides once; the implementation stays independent."""
    facade = sys.modules.get("nexgen_local.cli")
    return getattr(facade, "_config", get_config)(args)
