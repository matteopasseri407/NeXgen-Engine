"""`nexgen orca quota`: the exit code an automation's precheck reads. No test calls the real Orca."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_orca_world  # noqa: E402
from fake_orca_world import _run  # noqa: E402

world = fake_orca_world.world  # the fixture, used by name


def _limits(**used):
    return {"claude": {"provider": "claude", "status": "ok",
                       **{window: {"usedPercent": percent} for window, percent in used.items()}}}


@pytest.mark.parametrize("used, plain, missing", [
    ({"session": 10, "weekly": 94.9}, 0, 1),
    ({"session": 10, "weekly": 95}, 1, 0),
    ({"session": 100}, 1, 0),
    ({"session": 1, "weekly": 1, "monthly": 99}, 1, 0),
])
def test_one_window_at_the_threshold_is_out_of_quota(world, capsys, used, plain, missing):
    world.set(limits=_limits(**used))
    assert _run(capsys, "orca", "quota", "claude")[0] == plain
    assert _run(capsys, "orca", "quota", "claude", "--missing")[0] == missing


def test_the_threshold_can_be_moved(world, capsys):
    world.set(limits=_limits(session=60))
    assert _run(capsys, "orca", "quota", "claude", "--below", "50")[0] == 1


def test_json_gives_the_numbers_and_only_the_public_account_list_is_asked(world, capsys):
    world.set(limits=_limits(session=12, weekly=40))
    code, out = _run(capsys, "orca", "quota", "claude", "--json")
    answer = json.loads(out)
    assert code == 0
    assert answer["windows"] == {"session": 12.0, "weekly": 40.0}
    assert answer["known"] is True and answer["has_quota"] is True
    assert world.calls() == [["account", "list", "--json"]]


def test_opencode_is_read_under_the_name_orca_files_it(world, capsys):
    world.set(limits={"opencodeGo": {"session": {"usedPercent": 99}}})
    assert _run(capsys, "orca", "quota", "opencode")[0] == 1


@pytest.mark.parametrize("answers", [
    {},  # Orca does not answer
    {"limits": {}},  # the provider is not listed
    {"limits": {"claude": None}},
    {"limits": {"claude": {"session": None, "weekly": None, "status": "error"}}},
])
@pytest.mark.parametrize("extra, expected", [((), 0), (("--missing",), 1)])
def test_an_unknown_quota_starts_the_main_automation_and_not_the_reserve(world, capsys, answers, extra, expected):
    from nexgen_core.cli import main

    world.set(**answers)
    assert main(["orca", "quota", "claude", *extra]) == expected
    said = capsys.readouterr()
    assert said.out == ""
    assert "unknown" in said.err


def test_without_orca_the_main_automation_still_starts(world, capsys, monkeypatch):
    monkeypatch.delenv("ORCA_CLI_COMMAND")
    monkeypatch.setenv("PATH", str(world.tmp_path / "empty"))
    assert _run(capsys, "orca", "quota", "claude")[0] == 0


_PLANS = {"claude": {"session": {"usedPercent": 1}}, "opencodeGo": {"session": {"usedPercent": 99}}, "kimi": None,
          "minimaxApiKeyConfigured": False, "claudeTarget": {"runtime": "host"}, "inactiveClaudeAccounts": []}


@pytest.mark.parametrize("name", ["opencodeGo", "opencodego", "opencode-go", "OpenCode_Go", "opencode", "opencode2"])
def test_a_plan_is_found_however_its_name_is_spelled(world, capsys, name):
    world.set(limits=_PLANS)
    assert _run(capsys, "orca", "quota", name)[0] == 1


@pytest.mark.parametrize("name", ["opencodGo", "claudeTarget", "minimaxApiKeyConfigured", ""])
@pytest.mark.parametrize("extra", [(), ("--missing",), ("--json",)])
def test_a_name_orca_does_not_list_stops_the_automation_and_says_the_valid_ones(world, capsys, name, extra):
    from nexgen_core.cli import main

    world.set(limits=_PLANS)
    assert main(["orca", "quota", name, *extra]) == 2
    said = capsys.readouterr()
    assert "claude, kimi, opencode, opencode-go" in said.err
    assert "Target" not in said.err.split(":", 1)[1] and "Configured" not in said.err.split(":", 1)[1]
    if "--json" in extra:
        assert json.loads(said.out)["ok"] is False
    else:
        assert said.out == ""


def test_a_listed_plan_with_no_windows_stays_unknown(world, capsys):
    world.set(limits=_PLANS)
    assert _run(capsys, "orca", "quota", "kimi")[0] == 0
    assert _run(capsys, "orca", "quota", "kimi", "--missing")[0] == 1


# --- Daily share: on request, remembered in one small state file -------------------------------

from datetime import datetime, timedelta, timezone  # noqa: E402

from nexgen_core import orca_quota  # noqa: E402

WEEKLY_RESET = "2026-12-29T01:00:00Z"   # 02:00 in Rome
NEXT_WEEKLY_RESET = "2027-01-05T01:00:00Z"


def _rome_clock(monkeypatch, month, day, hour=12, year=2026):
    """Freeze local time in Rome winter time (+01:00), the zone of every case in the spec."""
    zone = timezone(timedelta(hours=1), "Europe/Rome")
    monkeypatch.setattr(orca_quota, "local_now", lambda: datetime(year, month, day, hour))
    monkeypatch.setattr(orca_quota, "to_local",
                        lambda moment: moment.astimezone(zone).replace(tzinfo=None) if moment.tzinfo else moment)


def _window(used, reset=WEEKLY_RESET, minutes=10080):
    return {"usedPercent": used, "resetsAt": reset, "windowMinutes": minutes}


def _plan(weekly=None, monthly=None, session=None):
    windows = {
        "session": session or _window(10, "2026-12-25T21:00:00Z", 300),
        "weekly": weekly or _window(34),
    }
    if monthly is not None:
        windows["monthly"] = monthly
    return {"claude": {"provider": "claude", "status": "ok", **windows}}


def _quota_json(capsys, *argv):
    code, out = _run(capsys, "orca", "quota", *argv, "--json")
    return code, json.loads(out)


def _quota_json_summary(capsys):
    code, out = _run(capsys, "orca", "quota", "--json")
    return code, json.loads(out)


def test_off_is_byte_for_byte_what_it_was_before(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(96)))
    before = _run(capsys, "orca", "quota", "claude", "--json")
    plain_before = _run(capsys, "orca", "quota", "claude")
    off_code, off_out = _run(capsys, "orca", "quota", "claude", "--daily", "off", "--json")
    after = _run(capsys, "orca", "quota", "claude", "--json")
    plain_after = _run(capsys, "orca", "quota", "claude")
    assert before == after and plain_before == plain_after
    assert off_code == before[0] == 1 and json.loads(off_out) == json.loads(before[1])
    assert set(json.loads(before[1])) == {"ok", "changed", "provider", "known", "has_quota", "below", "windows"}


def test_the_day_cap_divides_what_is_left_by_the_days_left(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--daily", "on")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 0
    assert answer["daily"]["days"] == 4
    assert answer["daily"]["cap"] == 50.5
    assert answer["daily"]["start"] == 34.0
    world.set(limits=_plan(weekly=_window(51)))
    code, said = _run(capsys, "orca", "quota", "claude")
    assert code == 1
    assert "50.5" in said and "51" in said and "67" in said and "tomorrow" in said.lower()
    assert _run(capsys, "orca", "quota", "claude", "--missing")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 1 and answer["has_quota"] is False
    assert {"daily", "windows", "known", "below", "provider", "has_quota", "ok", "changed"} <= set(answer)
    assert answer["windows"] == {"session": 10.0, "weekly": 51.0}


def test_keep_and_excluded_days_change_the_cap(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--daily", "on",
                "--keep", "26", "--days-off", "2026-12-28")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 0
    assert answer["daily"]["days"] == 3
    assert round(answer["daily"]["cap"], 2) == 47.33


def test_an_excluded_day_is_always_no(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 28)
    world.set(limits=_plan(weekly=_window(1)))
    assert _run(capsys, "orca", "quota", "claude", "--daily", "on",
                "--days-off", "2026-12-28")[0] == 1
    code, said = _run(capsys, "orca", "quota", "claude")
    assert code == 1 and "excluded" in said.lower()
    assert _run(capsys, "orca", "quota", "claude", "--missing")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 1 and answer["has_quota"] is False
    assert answer["daily"]["reason"] == "excluded"


def test_a_new_day_starts_from_its_first_reading(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--daily", "on")[0] == 0
    _rome_clock(monkeypatch, 12, 26)
    world.set(limits=_plan(weekly=_window(40)))
    code, answer = _quota_json(capsys, "claude")
    assert code == 0
    assert answer["daily"]["days"] == 3 and answer["daily"]["cap"] == 60.0
    assert answer["daily"]["start"] == 40.0


def test_a_renewed_window_starts_from_its_first_reading(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 29, hour=9)
    world.set(limits=_plan(weekly=_window(3, NEXT_WEEKLY_RESET)))
    assert _run(capsys, "orca", "quota", "claude", "--daily", "on")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 0
    assert answer["daily"]["days"] == 7
    assert round(answer["daily"]["cap"], 2) == 16.86


def test_a_falling_reading_with_a_new_reset_rewrites_the_start(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(40)))
    assert _run(capsys, "orca", "quota", "claude", "--daily", "on")[0] == 0
    world.set(limits=_plan(weekly=_window(5, NEXT_WEEKLY_RESET)))
    code, answer = _quota_json(capsys, "claude")
    assert code == 0
    assert answer["daily"]["start"] == 5.0
    assert answer["daily"]["days"] == 11
    stored = json.loads(orca_quota.state_path().read_text(encoding="utf-8"))
    assert stored["agents"]["claude"]["windows"]["weekly"]["start"] == 5.0


def test_an_old_or_missing_reading_counts_as_unknown_in_the_summary(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(90, "2026-12-20T01:00:00Z")))
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "claude" in said and "unknown" in said.lower()
    assert "full" not in said.lower() and "free" not in said.lower() and "out of quota" not in said.lower()
    world.set()
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "unknown" in said.lower()


def test_the_summary_shows_used_renewal_cap_and_what_is_left(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--daily", "on")[0] == 0
    world.set(limits=_plan(weekly=_window(44)))
    code, said = _run(capsys, "orca", "quota")
    assert code == 0
    line = next(line for line in said.splitlines() if line.startswith("claude"))
    assert "44" in line and "2026-12-29" in line and "50.5" in line and "6.5" in line


def test_orca_not_answering_behaves_as_before_with_daily_on_or_off(world, capsys, monkeypatch):
    from nexgen_core.cli import main
    _rome_clock(monkeypatch, 12, 25)
    world.set()
    assert main(["orca", "quota", "claude", "--daily", "on"]) == 0
    said = capsys.readouterr()
    assert said.out == "" and "unknown" in said.err
    assert main(["orca", "quota", "claude", "--missing"]) == 1
    said = capsys.readouterr()
    assert said.out == "" and "unknown" in said.err
    assert main(["orca", "quota", "claude", "--daily", "off"]) == 0
    capsys.readouterr()
    assert main(["orca", "quota", "claude", "--missing"]) == 1
    assert "unknown" in capsys.readouterr().err


def test_a_damaged_state_file_is_said_and_reading_restarts_today(world, capsys, monkeypatch):
    from nexgen_core.cli import main
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(12)))
    path = orca_quota.state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    assert main(["orca", "quota", "claude"]) == 0
    said = capsys.readouterr()
    assert "state" in said.err.lower()
    assert main(["orca", "quota", "claude", "--daily", "on"]) == 0
    capsys.readouterr()
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["agents"]["claude"]["windows"]["weekly"]["start"] == 12.0


def test_dst_inside_the_window_counts_dates_not_hours():
    today = datetime(2026, 10, 24, 12, 0)
    reset = datetime(2026, 10, 27, 2, 0)
    assert orca_quota.days_to_reset(today, reset, []) == 3


def test_the_tightest_long_window_decides(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34),
                           monthly=_window(34, "2027-01-01T01:00:00Z", 43200)))
    assert _run(capsys, "orca", "quota", "claude", "--daily", "on")[0] == 0
    world.set(limits=_plan(weekly=_window(44),
                           monthly=_window(44, "2027-01-01T01:00:00Z", 43200)))
    code, answer = _quota_json(capsys, "claude")
    assert code == 1 and answer["daily"]["window"] == "monthly"
    assert round(answer["daily"]["cap"], 2) == 43.43


def test_a_start_already_beyond_the_keep_is_no(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(80)))
    assert _run(capsys, "orca", "quota", "claude", "--daily", "on", "--keep", "26")[0] == 1
    code, answer = _quota_json(capsys, "claude")
    assert code == 1 and answer["has_quota"] is False


def test_the_summary_speaks_json_too(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(44)))
    code, answer = _quota_json_summary(capsys)
    assert code == 0 and answer["providers"]["claude"]["known"] is True
    assert answer["providers"]["claude"]["windows"]["weekly"] == 44.0


def test_the_daily_message_is_italian(world, capsys, monkeypatch):
    from nexgen_core import i18n
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--daily", "on")[0] == 0
    i18n.set_language("it")
    world.set(limits=_plan(weekly=_window(51)))
    code, said = _run(capsys, "orca", "quota", "claude")
    assert code == 1
    assert "parte di oggi" in said.lower() and "50,5" in said and "51%" in said and "67%" in said
