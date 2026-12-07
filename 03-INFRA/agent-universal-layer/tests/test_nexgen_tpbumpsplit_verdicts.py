"""The verdict-file reading moved out of thirdparty_bump: same names from both places, same behavior."""
from __future__ import annotations

import inspect
import json
import sys
import time
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import thirdparty_bump as bump  # noqa: E402
from nexgen_core import thirdparty_bump_verdicts as verdicts  # noqa: E402


def test_every_name_is_still_importable_from_thirdparty_bump():
    for name in ("GUARD_FILE_NAME", "GUARD_FRESH_HOURS", "_guard_file", "_read_guard", "_guard_fresh",
                 "read_guard_payload", "refresh_verdicts"):
        assert getattr(bump, name) is getattr(verdicts, name)
    assert verdicts.GUARD_FILE_NAME == "third-party-guard.json" and verdicts.GUARD_FRESH_HOURS == 24


def test_the_verdict_file_is_read_from_the_state_folder_and_goes_stale_after_a_day(tmp_path: Path):
    assert verdicts.read_guard_payload(tmp_path) is None
    path = verdicts._guard_file(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"checked_at": time.time(), "auto": []}), encoding="utf-8")
    assert verdicts.read_guard_payload(tmp_path)["auto"] == []
    assert verdicts._guard_fresh(verdicts.read_guard_payload(tmp_path)) is True
    assert verdicts._guard_fresh({"checked_at": time.time() - 25 * 3600}) is False
    assert verdicts._guard_fresh({"checked_at": "soon"}) is False and verdicts._guard_fresh(None) is False
    path.write_text("[1, 2]", encoding="utf-8")
    assert verdicts.read_guard_payload(tmp_path) is None


def test_the_refresh_keeps_its_signature():
    assert list(inspect.signature(verdicts.refresh_verdicts).parameters) == ["home", "vault_data", "state_dir"]
