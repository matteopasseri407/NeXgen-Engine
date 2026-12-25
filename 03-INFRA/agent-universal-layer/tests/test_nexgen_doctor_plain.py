"""The doctor a person reads: one line of verdict, one entry per problem, the repeats folded.

Before, the same warning printed once per occurrence (73 lines for one cause) and the verdict was the last
thing on the page. Now the top line says how many things need fixing and how many notices there are; each
problem appears once, worst first, with what happened, why, and the command that fixes it; `--verbose` still
lists everything and `--json` stays complete.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.doctor_logs import capture_log_warnings  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import CheckOutcome, Report, Severity  # noqa: E402 - sys.path shim for cloned checkout


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _broken(ident, message, action=None, why=None):
    return CheckOutcome(id=ident, severity=Severity.BROKEN, message=message, action=action, why=why)


def _ok(n):
    return [CheckOutcome(id=f"ok.{i}", severity=Severity.OK, message="fine") for i in range(n)]


def test_a_clean_report_is_one_line():
    report = Report()
    for outcome in _ok(5):
        report.add(outcome)
    text = report.format_human()
    assert text.strip().splitlines() == ["Everything is aligned and working (5 checks passed)."]


def test_the_first_line_is_the_verdict_with_counts():
    report = Report()
    report.add(_broken("a", "Codex has no pointer", "Run 'nexgen sync'"))
    report.add(_broken("b", "The catalog is missing", "Run 'nexgen sync'"))
    report.add(CheckOutcome(id="w", severity=Severity.WARN, message="A thing to know"))
    for outcome in _ok(3):
        report.add(outcome)
    lines = report.format_human().splitlines()
    assert lines[0] == "2 things to fix, 1 notice."
    assert lines[-1] == "(3 checks passed)"


def test_a_notice_alone_is_not_a_problem():
    report = Report()
    report.add(CheckOutcome(id="w", severity=Severity.WARN, message="A thing to know"))
    assert report.format_human().splitlines()[0] == "Nothing to fix, 1 notice."


def test_the_same_problem_many_times_is_one_entry_with_a_count_and_three_names():
    report = Report()
    for name in ("claude", "codex", "opencode", "antigravity", "desktop"):
        report.add(_broken(f"pointer.{name}", "The pointer to the instructions is missing", "Run 'nexgen sync'"))
    text = report.format_human()
    assert text.count("The pointer to the instructions is missing") == 1
    assert "5 times" in text
    assert "pointer.claude, pointer.codex, pointer.opencode" in text
    assert "pointer.antigravity" not in text
    assert text.splitlines()[0] == "1 thing to fix, 0 notices."


def test_each_problem_says_what_why_and_the_command():
    report = Report()
    report.add(_broken("a", "Codex has no pointer", "Run 'nexgen sync'", why="the first sync never ran"))
    text = report.format_human()
    assert "Codex has no pointer" in text
    assert "Why: the first sync never ran" in text
    assert "Fix: Run 'nexgen sync'" in text


def test_problems_come_before_what_could_not_be_checked():
    report = Report()
    report.add(CheckOutcome(id="u", severity=Severity.UNDETERMINED, message="Scheduler not checked here"))
    report.add(_broken("a", "A real problem", "Run 'nexgen sync'"))
    text = report.format_human()
    assert text.index("A real problem") < text.index("Scheduler not checked here")


def test_verbose_still_lists_every_occurrence_as_before():
    report = Report()
    for name in ("claude", "codex", "opencode"):
        report.add(_broken(f"pointer.{name}", "The pointer is missing", "Run 'nexgen sync'"))
    for outcome in _ok(2):
        report.add(outcome)
    verbose = report.format_human(verbose=True)
    assert verbose.count("The pointer is missing") == 3
    assert "[OK] ok.0" in verbose


def test_json_stays_complete():
    report = Report()
    for name in ("claude", "codex", "opencode"):
        report.add(_broken(f"pointer.{name}", "The pointer is missing", "Run 'nexgen sync'"))
    data = json.loads(report.format_json())
    assert data["broken_count"] == 3 and len(data["broken"]) == 3


def test_a_logged_warning_repeated_becomes_one_notice():
    logger = logging.getLogger("nexgen_core.config")
    with capture_log_warnings() as logged:
        for _ in range(33):
            logger.warning("%s names retired target(s) %s: they were skipped.", "manifest.yaml", "gone-too, gone-cli")
    assert logged == [("manifest.yaml names retired target(s) gone-too, gone-cli: they were skipped.", 33)]


def test_a_logged_warning_is_listed_in_the_plain_report_once_with_its_count():
    report = Report()
    report.add(CheckOutcome(id="log.warning", severity=Severity.WARN, message="Two assistants are retired (×33)",
                            shown=True, action="Remove them from manifest.yaml"))
    text = report.format_human()
    assert text.count("Two assistants are retired") == 1
    assert text.splitlines()[0] == "Nothing to fix, 1 notice."


def test_nothing_is_written_to_stderr_while_the_logs_are_captured(capsys):
    logger = logging.getLogger("nexgen_core.config")
    with capture_log_warnings():
        logger.warning("something worth one line")
    assert capsys.readouterr().err == ""


def test_the_retired_targets_warning_says_what_to_remove_and_what_to_run(monkeypatch):
    from nexgen_core import config

    monkeypatch.setattr(config, "RETIRED_TARGETS", frozenset({"gone-cli", "gone-too"}))
    from nexgen_core.config import drop_retired_targets

    config._WARNED_RETIRED.clear()
    entries = [{"targets": ["claude", "gone-too", "gone-cli"]}]
    with capture_log_warnings() as logged:
        for _ in range(3):
            drop_retired_targets([{"targets": ["claude", "gone-too", "gone-cli"]}], ("targets",), Path("manifest.yaml"))
    (message, count), = logged
    assert count == 1, "the manifest is read many times in one run and the warning is said once"
    assert "gone-cli, gone-too" in message and "nexgen doctor --fix" in message
    assert entries  # the helper under test never touches what it was not given


def _memory_report(monkeypatch, tmp_path, *, summary=False):
    """`nexgen doctor` with the checks out of the way, on a computer whose home is `tmp_path`."""
    from nexgen_core import doctor

    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    for name in ("VAULT_LIBRARY_URL", "AGENT_STATE_DIR", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("nexgen_core.machine_variables.machine_gives", lambda name, home: False)

    def clean(self, apply_remedies=False):
        report = Report()
        report.add(_ok(1)[0])
        return report

    monkeypatch.setattr(doctor.Doctor, "run_diagnostics", clean)
    monkeypatch.setattr(doctor, "companion_skill_notes", lambda *a: [])
    return doctor.diagnose(summary=summary)


def test_a_memory_that_is_not_set_up_is_a_thing_to_fix_with_its_command(monkeypatch, tmp_path):
    text = _memory_report(monkeypatch, tmp_path).format_human()

    assert "Nothing to fix" not in text and "Everything is aligned" not in text
    assert text.splitlines()[0] == "1 thing to fix, 0 notices."
    assert "nexgen init --memory local --yes" in text


def test_the_one_line_summary_the_updater_reads_does_not_count_the_memory(monkeypatch, tmp_path):
    assert _memory_report(monkeypatch, tmp_path, summary=True).broken == []
