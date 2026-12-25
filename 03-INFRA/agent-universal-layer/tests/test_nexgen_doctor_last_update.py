"""The doctor says in one line that the last update was undone, with the reason its record keeps."""
from __future__ import annotations

import pytest

from nexgen_core import release_trust, update_channel, updater_lock, updater_record
from nexgen_core.checks.update_checks import check_last_update, check_signature_tool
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


def _cut(state, step="apply"):
    updater_lock.write_journal(state, target_label="v9.0.0", previous_label="v8.0.0", step=step)


def test_an_update_that_was_cut_off_is_a_thing_to_fix_with_its_version_and_command(tmp_path):
    _cut(tmp_path)
    report = Report()
    report.add(check_last_update(tmp_path))

    said = report.format_human()
    assert "v9.0.0" in said and "nexgen update --yes" in said
    assert "Nothing to fix" not in said


@pytest.mark.parametrize("recorded", ["v9.0.0", ""])
def test_a_way_back_that_failed_names_the_version_even_when_its_record_does_not(tmp_path, recorded):
    """The 4.2.0 wrote «The last update, to , failed» because its record had no version."""
    _cut(tmp_path, step="rollback")
    updater_record.write(tmp_path, {"outcome": "rollback_failed", "to": recorded, "step": "apply"})

    outcome = check_last_update(tmp_path)

    assert outcome.severity == Severity.BROKEN
    assert "v9.0.0" in outcome.message and outcome.action == "nexgen update --yes"


def test_the_update_that_is_running_does_not_count_against_itself(tmp_path):
    """Its own doctor runs while the journal is there: one failure more would send every update back."""
    updater_record.write(tmp_path, {"outcome": "rollback_failed", "to": "v9.0.0"})
    with updater_lock.exclusive(tmp_path):
        _cut(tmp_path)
        assert check_last_update(tmp_path) is None
    assert check_last_update(tmp_path).severity == Severity.BROKEN


@pytest.mark.parametrize("channel, words", [("stable", "updates still arrive"), ("nightly", "Updates are stopped")])
def test_without_gpg_the_doctor_says_what_happens_to_updates_and_how_to_install_it(tmp_path, monkeypatch, channel, words):
    monkeypatch.setattr(release_trust, "gpg_binary", lambda: None)
    (tmp_path / update_channel.CHANNEL_FILE).write_text(channel + "\n", encoding="utf-8")

    outcome = check_signature_tool(tmp_path)

    assert outcome.severity == Severity.WARN and outcome.shown
    assert words in outcome.message
    assert "install" in outcome.action
    monkeypatch.setattr(release_trust, "gpg_binary", lambda: "/usr/bin/gpg")
    assert check_signature_tool(tmp_path) is None


def test_the_doctor_runs_the_check():
    from nexgen_core import doctor_registry

    ran: list[str] = []

    class Machine:
        vault_data = home = state_dir = engine_root = None

    class Checks:
        def __getattr__(self, name):
            return None  # only the registration is looked at: nothing is run

    doctor_registry.environment_checks(Checks(), lambda check_id, produce, resource=None: ran.append(check_id), Machine())

    assert "update.last" in ran and "update.signature_tool" in ran
