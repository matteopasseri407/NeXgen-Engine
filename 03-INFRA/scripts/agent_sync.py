#!/usr/bin/env python3
"""agent_sync — NeXgen Engine v2 Entrypoint.

Forwards all CLI commands and operations to the nexgen_core package.
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.cli import main  # noqa: E402 - sys.path shim for cloned checkout

if __name__ == "__main__":
    sys.exit(main())
