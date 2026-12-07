"""OpenClaw adapter: the product's installed footprint, and no hook.

OpenClaw is served like the other CLIs: its MCP servers, its skills, its instructions. Its guardrail
plugin is gone from the engine, so this adapter registers no hook, and it carries no save reminder
either. What it answers is the question the renderers must not guess: is OpenClaw on this machine?
OpenClaw writes `openclaw.json` itself the first time it is configured and the engine only patches an
existing one, so that file is a valid signal here (unlike the patch file of a harness the engine fills).
"""
from __future__ import annotations

import shutil
from pathlib import Path

from nexgen_core.paths import openclaw_config
from nexgen_core.runtimes.base import Runtime


class OpenClawRuntime(Runtime):
    """The OpenClaw adapter."""

    name = "openclaw"

    def is_installed(self, home: Path) -> bool:
        """Whether OpenClaw configured itself on this machine, or its launcher is on the PATH."""
        return openclaw_config(home).is_file() or bool(shutil.which("openclaw"))

    def install_guardrail(
        self, home: Path, hook_source: Path, engine_hooks_dir: Path
    ) -> str | None:
        """No guardrail hookup: the plugin that did it was removed with the rest of OpenClaw's setup."""
        del home, hook_source, engine_hooks_dir
        return None
