"""Sync retires only the nightly schedule installed by the older engine."""
from __future__ import annotations

import sys
from types import SimpleNamespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import retired_nightly_schedule, scheduler  # noqa: E402 - sys.path shim for cloned checkout


def test_sync_removes_the_old_linux_timer_and_service(tmp_path, monkeypatch):
    unit_dir = tmp_path / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True)
    (unit_dir / retired_nightly_schedule.TIMER).write_text(
        "Description=Nightly agent CLI and Orca server updates at 04:00 local time\n", encoding="utf-8")
    (unit_dir / retired_nightly_schedule.SERVICE).write_text(
        "Description=Nightly agent CLI and Orca server updates, then a Dreaming proposal\n", encoding="utf-8")
    calls = []
    monkeypatch.setattr(retired_nightly_schedule.sys, "platform", "linux")
    monkeypatch.setattr(scheduler, "_resolve_cmd", lambda _name: "systemctl")
    monkeypatch.setattr(scheduler, "_run_external", lambda args, **_kwargs: calls.append(args) or
                        SimpleNamespace(returncode=0))

    retired_nightly_schedule.retire(tmp_path, lambda _line: None)

    assert not (unit_dir / retired_nightly_schedule.TIMER).exists()
    assert not (unit_dir / retired_nightly_schedule.SERVICE).exists()
    assert any("disable" in call for call in calls)


def test_sync_leaves_an_unrelated_timer_alone(tmp_path, monkeypatch):
    unit_dir = tmp_path / ".config" / "systemd" / "user"
    unit_dir.mkdir(parents=True)
    timer = unit_dir / retired_nightly_schedule.TIMER
    timer.write_text("Description=Another user's timer\n", encoding="utf-8")
    monkeypatch.setattr(retired_nightly_schedule.sys, "platform", "linux")

    retired_nightly_schedule.retire(tmp_path, lambda _line: None)

    assert timer.read_text(encoding="utf-8") == "Description=Another user's timer\n"


def test_sync_removes_the_old_windows_task_and_wrapper(tmp_path, monkeypatch):
    wrapper = tmp_path / ".local" / "state" / retired_nightly_schedule.WRAPPER
    wrapper.parent.mkdir(parents=True)
    wrapper.write_text("' KnowledgeVault Agent Nightly\n", encoding="utf-8")
    deleted = []
    monkeypatch.setattr(retired_nightly_schedule.sys, "platform", "win32")
    monkeypatch.setattr(scheduler, "_delete_scheduled_task", lambda name: deleted.append(name) or True)

    retired_nightly_schedule.retire(tmp_path, lambda _line: None)

    assert deleted == [retired_nightly_schedule.TASK]
    assert not wrapper.exists()
