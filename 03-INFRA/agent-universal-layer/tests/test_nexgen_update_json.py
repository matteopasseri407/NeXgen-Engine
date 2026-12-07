"""`nexgen update --json` answers with one object, and a human summary of five lines at most.

A bot lets a person decide from a phone: it runs `--check --json`, shows what would change, waits for a yes, runs
`--yes --json` and reports. Everything a person reads goes to stderr in that mode; stdout is the one object, and
no program the updater starts is allowed to write into it.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys

import pytest
from conftest import REAL_VAULT
from test_nexgen_update_command import _env, _git, _upgrade_fixture
from test_nexgen_update_steps import SLOW_APPLY_ENTRY

SCRIPT = REAL_VAULT / "03-INFRA" / "scripts" / "nexgen_core" / "updater.py"
ENTRY = "03-INFRA/scripts/nexgen_core/cli/__init__.py"
NOISY_ENTRY = (
    "import sys\n"
    "verbs = sys.argv[1:]\n"
    "if verbs[:2] == ['doctor', '--summary']:\n"
    "    print('FAIL=0 OK=1 WARN=0 UNDETERMINED=0')\n"
    "elif verbs[:1] == ['apply']:\n"
    "    print('NOISE from a program the updater started')\n"
    "else:\n"
    "    sys.exit(2)\n"
)


@pytest.fixture(autouse=True)
def english():
    from nexgen_core import i18n

    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _load_updater():
    spec = importlib.util.spec_from_file_location("nexgen_update_json_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _publish(origin, entry: str) -> None:
    (origin / ENTRY).write_text(entry, encoding="utf-8")
    _git(origin, "commit", "-am", "release v0.2.0 with another entry")
    _git(origin, "tag", "-f", "v0.2.0")


def test_a_good_update_is_one_object_and_the_doctor_is_counted_before_and_after(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)

    code = updater.main(["--yes", "--allow-unverified", "--json"], environ=_env(engine))

    out = capsys.readouterr().out
    answer = json.loads(out)  # the whole of stdout is one object
    assert code == 0
    assert (answer["from"], answer["to"], answer["updated"], answer["rolled_back"], answer["error"]) == ("v0.1.0", "v0.2.0", True, False, None)
    assert [step["name"] for step in answer["steps"]] == ["fetch", "doctor-before", "merge", "apply", "deploy", "doctor-after"]
    assert all(step["outcome"] == "ok" and step["seconds"] >= 0 for step in answer["steps"])
    assert answer["doctor"] == {"before": {"fail": 0, "ok": 1, "warn": 0}, "after": {"fail": 0, "ok": 1, "warn": 0}}


def test_the_check_says_what_would_change_and_changes_nothing(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    code = updater.main(["--check", "--json"], environ=_env(engine))

    answer = json.loads(capsys.readouterr().out)
    assert code == 0
    assert (answer["from"], answer["to"], answer["updated"], answer["available"]) == ("v0.1.0", "v0.2.0", False, True)
    assert [step["name"] for step in answer["steps"]] == ["fetch"]
    assert answer["notes"] == ["- Release 0.2.0."], "the check must show what would change"
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before


def test_nothing_to_do_is_a_success_that_updated_nothing(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 0
    capsys.readouterr()

    code = updater.main(["--yes", "--json"], environ=_env(engine))

    answer = json.loads(capsys.readouterr().out)
    assert code == 0
    assert (answer["updated"], answer["available"], answer["error"]) == (False, False, None)


def test_a_step_that_runs_out_of_time_is_reported_with_its_step_and_its_remedy(tmp_path, capsys):
    updater = _load_updater()
    origin, engine = _upgrade_fixture(tmp_path)
    _publish(origin, SLOW_APPLY_ENTRY)

    code = updater.main(
        ["--yes", "--allow-unverified", "--json"], environ={**_env(engine), "NEXGEN_UPDATE_TIMEOUT_SCALE": "0.005"},
    )

    answer = json.loads(capsys.readouterr().out)
    assert code == 1
    assert (answer["updated"], answer["rolled_back"]) == (False, True)
    assert answer["error"]["step"] == "apply"
    assert "NEXGEN_UPDATE_TIMEOUT_SCALE" in answer["error"]["remedy"]
    assert [(step["name"], step["outcome"]) for step in answer["steps"]][-1] == ("apply", "timeout")


def test_without_a_keyboard_the_answer_says_what_to_type(tmp_path, capsys, monkeypatch):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)

    class NoKeyboard:
        def isatty(self) -> bool:
            return False

    monkeypatch.setattr(sys, "stdin", NoKeyboard())
    code = updater.main(["--allow-unverified", "--json"], environ=_env(engine))

    answer = json.loads(capsys.readouterr().out)
    assert code == 2
    assert answer["error"]["step"] == "confirm"
    assert "nexgen update --yes" in answer["error"]["remedy"]


def test_a_program_the_updater_starts_cannot_write_into_the_answer(tmp_path):
    origin, engine = _upgrade_fixture(tmp_path)
    _publish(origin, NOISY_ENTRY)

    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--yes", "--allow-unverified", "--json"], env=_env(engine),
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120,
    )

    assert json.loads(done.stdout)["updated"] is True, done.stdout
    assert "NOISE" in done.stderr


def test_the_human_summary_is_five_lines_at_most_and_says_what_changed(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)

    assert updater.main(["--yes", "--allow-unverified"], environ=_env(engine)) == 0

    lines = capsys.readouterr().out.rstrip().splitlines()
    start = next(index for index, line in enumerate(lines) if "installed" in line)
    summary = lines[start:]
    assert len(summary) <= 6
    text = "\n".join(summary)
    assert "NeXgen Engine v0.2.0 installed: doctor reports no failures." in text
    assert "v0.1.0" in text and " in " in text and "s." in text
    assert "Release 0.2.0." in text, "the release notes of the new version are not in the summary"
    assert "Doctor: 0 fail" in text


def test_the_answer_and_the_summary_name_the_commit_before_the_update_and_the_command_that_goes_back_to_it(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    before = _git(engine, "rev-parse", "HEAD").stdout.strip()

    assert updater.main(["--yes", "--allow-unverified", "--json"], environ=_env(engine)) == 0

    captured = capsys.readouterr()
    answer = json.loads(captured.out)
    command = f"git -C {engine} reset --hard {before}"
    assert answer["previous_commit"] == before
    assert answer["rollback_command"] == command
    assert command in captured.err, "the person's summary carries the same command"
    subprocess.run(command.split(), check=True, capture_output=True)
    assert _git(engine, "rev-parse", "HEAD").stdout.strip() == before


def test_an_update_that_changed_nothing_has_no_command_to_go_back(tmp_path, capsys):
    updater = _load_updater()
    _origin, engine = _upgrade_fixture(tmp_path)
    assert updater.main(["--check", "--json"], environ=_env(engine)) == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer["previous_commit"] is None and answer["rollback_command"] is None
