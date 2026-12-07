"""`nexgen doctor` names an engine task or launcher left in an old form, with the remedy."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core.checks import windows_forms  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402


def _machine(monkeypatch, command: str):
    """A Windows machine whose tasks all start `command`; the real Task Scheduler is never asked."""
    monkeypatch.setattr(i18n, "_language", "en")
    monkeypatch.setattr(windows_forms.sys, "platform", "win32")
    monkeypatch.setattr(windows_forms.scheduler, "host_mutations_disabled", lambda: False)
    monkeypatch.setattr(windows_forms.scheduler, "_run_external", lambda args, **k: subprocess.CompletedProcess(
        args, 0, f"<Command>{command}</Command>", ""))


def test_old_task_and_old_launcher_are_named_with_the_remedy(tmp_path, monkeypatch):
    _machine(monkeypatch, "C:\\Users\\x\\nexgen.cmd")
    bin_dir = tmp_path / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "agent-sync.cmd").write_text(
        "rem NeXgen Engine auto-generated, do not edit by hand.\n", encoding="utf-8")
    outcome = windows_forms.check_windows_forms(tmp_path)
    assert outcome.severity == Severity.BROKEN
    assert "KnowledgeVault Agent Heartbeat" in outcome.message and "agent-sync.cmd" in outcome.message
    assert "nexgen sync" in outcome.action


def test_the_current_form_is_ok(tmp_path, monkeypatch):
    _machine(monkeypatch, "wscript.exe")
    assert windows_forms.check_windows_forms(tmp_path).severity == Severity.OK


def test_a_startup_backup_and_a_double_start_are_named(tmp_path, monkeypatch):
    _machine(monkeypatch, "wscript.exe")
    startup = windows_forms.scheduler_startup.startup_script(tmp_path / "AppData" / "Roaming")
    startup.parent.mkdir(parents=True)
    startup.write_text('processEnv("AGENT_ENGINE_ROOT")\nshell.Run x & " guard"\n', encoding="utf-8")
    startup.with_name(startup.name + ".bak-1.bak").write_text("old", encoding="utf-8")
    message = windows_forms.check_windows_forms(tmp_path).message
    assert ".vbs.bak-1.bak" in message and "a second start at sign-in" in message
