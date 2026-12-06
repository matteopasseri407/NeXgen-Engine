"""`nexgen info --json`: when the machine last completed a sync, or null.

The answer already exists on disk: the guard writes `agent-guard-liveness` in
the state folder at the end of a cycle. `last_sync_at` exposes its timestamp as
ISO 8601, and says null instead of inventing one when there is no record.
"""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.paths import resolve_state_dir  # noqa: E402
from nexgen_core.tools.info import get_engine_info  # noqa: E402


def _liveness(sandbox) -> Path:
    return resolve_state_dir(sandbox.home) / "agent-guard-liveness"


def test_last_sync_at_reads_the_guard_liveness_file(sandbox):
    stamp = time.time()
    liveness = _liveness(sandbox)
    liveness.parent.mkdir(parents=True, exist_ok=True)
    liveness.write_text(f"{stamp}\n9.9.9\nWARN=0\n", encoding="utf-8")

    value = get_engine_info(vault_data=sandbox.vault)["last_sync_at"]

    assert isinstance(value, str)
    parsed = datetime.fromisoformat(value)
    assert abs(parsed.timestamp() - stamp) < 5


def test_last_sync_at_is_null_without_a_record(sandbox):
    assert get_engine_info(vault_data=sandbox.vault)["last_sync_at"] is None


def test_an_unreadable_record_is_null_not_an_error(sandbox):
    liveness = _liveness(sandbox)
    liveness.parent.mkdir(parents=True, exist_ok=True)
    liveness.write_text("not-a-timestamp\n", encoding="utf-8")

    assert get_engine_info(vault_data=sandbox.vault)["last_sync_at"] is None
