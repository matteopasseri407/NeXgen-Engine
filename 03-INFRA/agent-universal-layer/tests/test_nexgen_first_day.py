"""The first day on a clean computer: what the installer, the reminders and the doctor owe the person.

Pinned: without Node no reminder hook is registered and the doctor says so; `--check` stops on what `--yes` stops
on; without a keyboard or `--yes` the installer exits non-zero; a person's own CLAUDE.md is named at the end,
with the command that adds the rules; the plain doctor report has a line for every warning.
"""
from __future__ import annotations

import builtins
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import bootstrap, bootstrap_runtime, first_run, runtimes, save_reminders  # noqa: E402
from nexgen_core.checks import save_reminder_checks  # noqa: E402
from nexgen_core.report import CheckOutcome, Report, Severity  # noqa: E402
from test_nexgen_init_short import machine  # noqa: E402,F401 - the fake computer of the first run

HOOKS = Path(__file__).resolve().parents[1] / "hooks"


def _claude_here(home: Path, monkeypatch) -> Path:
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(runtimes.REGISTRY["claude"], "is_installed", lambda home: True)
    for name, runtime in runtimes.REGISTRY.items():
        if name != "claude":
            monkeypatch.setattr(runtime, "is_installed", lambda home: False)
    return home / ".claude" / "settings.json"


def test_without_node_no_reminder_hook_is_registered_and_the_doctor_says_so(tmp_path, monkeypatch):
    settings_file = _claude_here(tmp_path, monkeypatch)
    monkeypatch.setattr(save_reminders, "which", lambda name: None)

    actions = runtimes.apply_all(home=tmp_path, engine_hooks_dir=HOOKS, reminders=save_reminders.ReminderSettings())

    assert "node " not in settings_file.read_text(encoding="utf-8")
    assert any("Node.js" in line for line in actions)
    outcomes = save_reminder_checks.check_save_reminders(tmp_path, tmp_path / "vault")
    assert [o.severity for o in outcomes if o.id == "save_reminders.node"] == [Severity.WARN]
    assert not [o for o in outcomes if "is registered" in o.message]


def test_a_hook_left_from_before_is_broken_without_node_and_the_next_sync_takes_it_back(tmp_path, monkeypatch):
    settings_file = _claude_here(tmp_path, monkeypatch)
    monkeypatch.setattr(save_reminders, "which", lambda name: "node")
    runtimes.apply_all(home=tmp_path, engine_hooks_dir=HOOKS, reminders=save_reminders.ReminderSettings())
    monkeypatch.setattr(save_reminders, "which", lambda name: None)

    outcomes = save_reminder_checks.check_save_reminders(tmp_path, tmp_path / "vault")
    assert [o.severity for o in outcomes if o.id == "save_reminders.node"] == [Severity.BROKEN]

    runtimes.apply_all(home=tmp_path, engine_hooks_dir=HOOKS, reminders=save_reminders.ReminderSettings())
    assert "node " not in settings_file.read_text(encoding="utf-8")


@pytest.mark.parametrize("flag", ["--check", "--yes"])
def test_a_missing_venv_stops_the_check_as_it_stops_the_install(machine, monkeypatch, capsys, tmp_path, flag):  # noqa: F811
    monkeypatch.setattr(bootstrap_runtime, "missing_imports", lambda: ["mcp"])
    monkeypatch.setattr(bootstrap_runtime, "uv_executable", lambda: None)
    monkeypatch.setattr(bootstrap_runtime, "resolve_runtime_dir", lambda: tmp_path / "no-runtime")
    real = bootstrap_runtime.importlib.util.find_spec
    monkeypatch.setattr(bootstrap_runtime.importlib.util, "find_spec",
                        lambda name, *a: None if name == "ensurepip" else real(name, *a))

    assert bootstrap.main([flag, "--root", str(machine)]) == 1

    assert "venv" in capsys.readouterr().out


def test_without_a_keyboard_and_without_yes_the_exit_code_says_nothing_was_set_up(machine, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(builtins, "input", lambda *a: pytest.fail("it asked"))
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)

    assert bootstrap.main(["--root", str(machine)]) == 2

    assert "--yes" in capsys.readouterr().out


def test_a_persons_own_claude_md_is_named_at_the_end_with_the_command(machine, monkeypatch, capsys):  # noqa: F811
    own = Path.home() / ".claude" / "CLAUDE.md"
    own.parent.mkdir(parents=True)
    own.write_text("# mine\n", encoding="utf-8")

    assert bootstrap.main(["--yes", "--root", str(machine)]) == 0

    out = capsys.readouterr().out
    assert "Nothing else is required" not in out and "Non serve altro" not in out
    assert first_run.rules_command(Path.home(), first_run.canonical_instructions(machine)) in out
    assert own.read_text(encoding="utf-8") == "# mine\n"


def test_the_plain_report_has_a_line_for_every_warning():
    report = Report()
    report.add(CheckOutcome("a", Severity.WARN, "first warning", action="do a"))
    report.add(CheckOutcome("b", Severity.WARN, "second warning", shown=True))

    page = report.format_human()

    assert "first warning" in page and "second warning" in page
    assert "do a" not in page  # the detail of a quiet one stays in -v
