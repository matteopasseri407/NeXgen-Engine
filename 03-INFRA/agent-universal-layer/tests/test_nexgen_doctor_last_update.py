"""The doctor says in one line that the last update was undone, with the reason its record keeps."""
from __future__ import annotations

from nexgen_core import updater_record
from nexgen_core.checks.update_checks import check_last_update
from nexgen_core.report import Report, Severity


def test_an_undone_update_is_one_warning_line_with_its_reason(tmp_path):
    updater_record.write(tmp_path, {"outcome": "rolled_back", "to": "v9.0.0", "step": "apply", "cause": "no signature"})
    updater_record.write(tmp_path, {"outcome": "stopped", "to": "v9.0.0"})  # an attempt that moved nothing

    outcome = check_last_update(tmp_path)

    assert outcome.severity == Severity.WARN
    assert "v9.0.0" in outcome.message and "no signature" in outcome.message and "\n" not in outcome.message
    report = Report()
    report.add(outcome)
    assert "no signature" in report.format_human()  # a warning that is shown, not only counted


def test_nothing_is_said_without_a_record_or_after_a_good_update(tmp_path):
    assert check_last_update(tmp_path) is None
    updater_record.write(tmp_path, {"outcome": "rolled_back", "to": "v9.0.0"})
    updater_record.write(tmp_path, {"outcome": "updated", "to": "v9.0.0"})
    assert check_last_update(tmp_path) is None


def test_the_doctor_runs_the_check():
    from nexgen_core import doctor_registry

    ran: list[str] = []

    class Machine:
        vault_data = home = state_dir = engine_root = None

    class Checks:
        def __getattr__(self, name):
            return None  # only the registration is looked at: nothing is run

    doctor_registry.environment_checks(Checks(), lambda check_id, produce, resource=None: ran.append(check_id), Machine())

    assert "update.last" in ran
