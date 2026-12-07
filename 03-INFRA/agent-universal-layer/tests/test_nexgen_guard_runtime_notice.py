"""Where host changes are off the guard says the engine environment was not provisioned, as a warning."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n, paths  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.action_notes import is_warning  # noqa: E402
from nexgen_core.guard import GuardRunner  # noqa: E402


def test_the_skipped_provisioning_is_said_and_is_not_a_change(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(i18n, "_language", "en")
    monkeypatch.setattr(paths, "installed_as_package", lambda: False)
    monkeypatch.setenv("NEXGEN_DISABLE_HOST_MUTATIONS", "1")
    actions: list[str] = []

    GuardRunner(vault_data=tmp_path / "vault", home=tmp_path / "home")._phase_runtime(actions)

    assert len(actions) == 1 and is_warning(actions[0])
    assert "Engine environment not provisioned (host mutations are disabled)" in actions[0]
