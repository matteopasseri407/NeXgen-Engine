"""The credential manager a person's own Vault may carry, and the old name that has to keep reaching it.

Before the engine had its own manager, `nexgen-secrets` was a script of the person's Vault
(`03-INFRA/scripts/nexgen-secrets.py`) and the name on the PATH was the Vault's launcher. Scripts and notes
written since call it with subcommands the engine's `nexgen secret` does not have (`get`, `set-oauth`, ...).
So the old name keeps one rule: if the Vault carries its own manager, the old name runs THAT, silently; without
one it is the engine's. `nexgen secret` is always the engine's. The doctor says once that a machine uses its own.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from nexgen_core.paths import resolve_vault_data

RELATIVE = Path("03-INFRA") / "scripts" / "nexgen-secrets.py"


def vault_manager(vault_data: Path | None = None) -> Path | None:
    """The Vault's own manager script, or None."""
    path = (Path(vault_data) if vault_data is not None else resolve_vault_data()) / RELATIVE
    return path if path.is_file() else None


def dispatch(argv: list[str]) -> int:
    """`nexgen-secrets ARGS`: the Vault's manager when there is one, else `nexgen secret ARGS`."""
    own = vault_manager()
    if own is not None:
        try:
            return subprocess.run([sys.executable, str(own), *argv], check=False).returncode
        except OSError as exc:  # nexgen: allow reason="a manager that cannot start is reported with its exit code, not a traceback"
            print(f"{own}: {exc}", file=sys.stderr)
            return 127
    from nexgen_core.cli import main

    return main(["secret", *argv])
