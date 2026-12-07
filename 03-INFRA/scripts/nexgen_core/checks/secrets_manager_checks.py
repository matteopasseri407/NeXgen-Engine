"""The doctor's one note when a machine runs the manager of its own Vault under the old name."""
from __future__ import annotations

from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.secrets_store import legacy

CHECK_ID = "secrets.own_manager"


def check_own_manager(vault_data: Path | None = None) -> CheckOutcome | None:
    """None without a manager of the Vault's own; else a note (green, nothing to fix)."""
    own = legacy.vault_manager(vault_data)
    if own is None:
        return None
    return CheckOutcome(
        id=CHECK_ID, severity=Severity.OK,
        message=t("This machine uses the manager of its own Vault ({path}) under the old name; "
                  "the engine's is `nexgen secret`.", path=own),
    )
