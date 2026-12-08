"""Windows refuses to delete the retired update-check task without an administrator: it is switched off and said.

`schtasks.exe` is a fake here: no test reads or writes the real Task Scheduler.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import scheduler  # noqa: E402

TASK = "NeXgen Engine Update Check"


def test_a_task_that_cannot_be_deleted_is_disabled_and_reported_once(tmp_path: Path, monkeypatch) -> None:
    calls: list[tuple[str, ...]] = []

    def schtasks(args, *, timeout=30):
        calls.append(tuple(args[1:]))
        if TASK not in args:
            return subprocess.CompletedProcess(list(args), 1, "", "not found")
        code = 1 if "/Delete" in args else 0
        return subprocess.CompletedProcess(list(args), code, "", "Access is denied." if code else "")

    monkeypatch.setattr(scheduler, "_run_external", schtasks)
    notes: list[str] = []

    scheduler._remove_legacy_update_check(tmp_path, notes.append)
    scheduler._remove_legacy_update_check(tmp_path, notes.append)

    assert ("/Change", "/TN", TASK, "/DISABLE") in calls
    wrapper = tmp_path / ".local" / "state" / "nexgen-update-check-hidden.vbs"
    assert wrapper.read_text(encoding="utf-8").startswith("' retired by NeXgen Engine")
    assert len(notes) == 1
    assert f'schtasks /Delete /TN "{TASK}" /F' in notes[0]
