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


# --- Pace: ask, divided or free, remembered in one small state file ----------------------------

from datetime import datetime, timedelta, timezone  # noqa: E402

from nexgen_core import orca_pace  # noqa: E402

WEEKLY_RESET = "2026-12-29T01:00:00Z"   # 02:00 in Rome
NEXT_WEEKLY_RESET = "2027-01-05T01:00:00Z"
RESET_THREE_DAYS = "2026-12-29T11:00:00Z"  # 12:00 in Rome, three days after 22/12 12:00


def _rome_clock(monkeypatch, month, day, hour=12, year=2026):
    """Freeze local time in Rome winter time (+01:00), the zone of every case in the spec."""
    zone = timezone(timedelta(hours=1), "Europe/Rome")
    monkeypatch.setattr(orca_pace, "local_now", lambda: datetime(year, month, day, hour))
    monkeypatch.setattr(orca_pace, "to_local",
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


def _plans(**agents):
    return {name: {"provider": name, "status": "ok", **windows} for name, windows in agents.items()}


def _quota_json(capsys, *argv):
    code, out = _run(capsys, "orca", "quota", *argv, "--json")
    return code, json.loads(out)


def _quota_json_summary(capsys):
    code, out = _run(capsys, "orca", "quota", "--json")
    return code, json.loads(out)


def test_ask_leaves_the_text_and_exit_code_as_before(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(60, RESET_THREE_DAYS)))
    code, said = _run(capsys, "orca", "quota", "claude")
    assert code == 0 and said == "claude has quota (session 10%, weekly 60%).\n"
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["state"] == "ask" and answer["ask"] is True
    assert {"ok", "changed", "provider", "known", "has_quota", "below", "windows"} <= set(answer)
    world.set(limits=_plan(weekly=_window(96)))
    code, said = _run(capsys, "orca", "quota", "claude")
    assert code == 1 and said == "claude is out of quota (session 10%, weekly 96%).\n"
    assert _run(capsys, "orca", "quota", "claude", "--missing")[0] == 0


def test_the_old_daily_switch_is_gone(world, capsys, monkeypatch):
    from nexgen_core.cli import main
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert main(["orca", "quota", "claude", "--daily", "on"]) == 2
    assert "--daily" in capsys.readouterr().err


def test_the_day_cap_divides_what_is_left_by_the_days_left(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["state"] == "daily" and answer["ask"] is False
    assert answer["daily"]["days"] == 4 and answer["daily"]["cap"] == 50.5 and answer["daily"]["start"] == 34.0
    world.set(limits=_plan(weekly=_window(51)))
    code, said = _run(capsys, "orca", "quota", "claude")
    assert code == 1 and "50.5" in said and "51" in said and "67" in said and "tomorrow" in said.lower()
    assert _run(capsys, "orca", "quota", "claude", "--missing")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 1 and answer["has_quota"] is False and answer["daily"]["reason"] == "over"
    assert {"daily", "windows", "known", "below", "provider", "has_quota", "ok", "changed", "state", "ask"} <= set(answer)
    assert answer["windows"] == {"session": 10.0, "weekly": 51.0}


def test_keep_and_excluded_days_change_the_cap(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily",
                "--keep", "26", "--days-off", "2026-12-28")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["daily"]["days"] == 3 and round(answer["daily"]["cap"], 2) == 47.33


def test_past_excluded_days_are_ignored(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily", "--days-off", "2026-12-24")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["daily"]["days"] == 4 and answer["daily"]["cap"] == 50.5
    stored = json.loads(orca_pace.state_path().read_text(encoding="utf-8"))
    assert stored["plans"]["claude"]["days_off"] == []
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "excluded" not in said.lower()


def test_an_excluded_day_is_always_no(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 28)
    world.set(limits=_plan(weekly=_window(1)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily", "--days-off", "2026-12-28")[0] == 1
    code, said = _run(capsys, "orca", "quota", "claude")
    assert code == 1 and "excluded" in said.lower()
    assert _run(capsys, "orca", "quota", "claude", "--missing")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 1 and answer["has_quota"] is False and answer["daily"]["reason"] == "excluded"
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "today is an excluded day" in said


def test_a_new_day_starts_from_its_first_reading(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    _rome_clock(monkeypatch, 12, 26)
    world.set(limits=_plan(weekly=_window(40)))
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["daily"]["days"] == 3 and answer["daily"]["cap"] == 60.0
    assert answer["daily"]["start"] == 40.0


def test_a_renewed_window_starts_from_its_first_reading(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 29, hour=9)
    world.set(limits=_plan(weekly=_window(3, NEXT_WEEKLY_RESET)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["daily"]["days"] == 7 and round(answer["daily"]["cap"], 2) == 16.86


def test_a_falling_reading_with_a_new_reset_rewrites_the_start(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(40)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    world.set(limits=_plan(weekly=_window(5, NEXT_WEEKLY_RESET)))
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["state"] == "ask" and "daily" not in answer
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["daily"]["start"] == 5.0 and answer["daily"]["days"] == 11
    stored = json.loads(orca_pace.state_path().read_text(encoding="utf-8"))
    assert stored["plans"]["claude"]["windows"]["weekly"]["start"] == 5.0


def test_an_answer_expires_when_resets_at_changes(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    world.set(limits=_plan(weekly=_window(34, NEXT_WEEKLY_RESET)))
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["state"] == "ask" and answer["ask"] is False and "daily" not in answer
    stored = json.loads(orca_pace.state_path().read_text(encoding="utf-8"))
    assert "claude" not in stored["plans"]
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "to ask" in said


def _two_plans(codex_weekly=None):
    session = _window(10, "2026-12-25T21:00:00Z", 300)
    return _plans(claude={"session": session, "weekly": _window(34)},
                  codex={"session": session, "weekly": codex_weekly or _window(20)},
                  opencodeGo={"weekly": _window(38)})


def test_an_answer_is_for_one_plan_only(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_two_plans())
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily", "--keep", "26")[0] == 0
    code, answer = _quota_json(capsys, "codex")
    assert code == 0 and answer["state"] == "ask" and "daily" not in answer
    code, answer = _quota_json_summary(capsys)
    states = {name: item["state"] for name, item in answer["providers"].items()}
    assert states == {"claude": "daily", "codex": "ask", "opencodeGo": "ask"}


def test_every_agent_of_a_plan_reads_the_same_answer(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_two_plans())
    assert _run(capsys, "orca", "quota", "opencode", "--pace", "daily")[0] == 0
    for agent in ("opencode2", "opencode-go"):
        code, answer = _quota_json(capsys, agent)
        assert code == 0 and answer["state"] == "daily" and answer["daily"]["start"] == 38.0


def test_each_answer_expires_with_its_own_window(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_two_plans())
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    assert _run(capsys, "orca", "quota", "codex", "--pace", "free")[0] == 0
    world.set(limits=_two_plans(codex_weekly=_window(2, NEXT_WEEKLY_RESET)))
    code, answer = _quota_json_summary(capsys)
    assert answer["providers"]["codex"]["state"] == "ask"
    assert answer["providers"]["claude"]["state"] == "daily"


def test_an_answer_outlives_a_reading_that_is_missing_for_a_moment(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_two_plans())
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    world.set(limits={"claude": {"status": "error"}})
    assert _run(capsys, "orca", "quota", "claude")[0] == 0
    world.set(limits=_two_plans())
    assert _quota_json(capsys, "claude")[1]["state"] == "daily"


@pytest.mark.parametrize("moved", ["2026-12-29T01:00:02Z", "2026-12-29T00:59:58Z"])
def test_a_reset_that_moves_by_seconds_is_not_a_renewal(world, capsys, monkeypatch, moved):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    assert _quota_json(capsys, "claude")[1]["daily"]["start"] == 34.0
    world.set(limits=_plan(weekly=_window(40, moved)))
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["state"] == "daily" and answer["daily"]["start"] == 34.0


def _empties_by_the_month():
    return _plans(opencodeGo={"weekly": _window(38),
                              "monthly": _window(62, "2027-01-14T01:00:00Z", 44640)})


def test_the_window_that_empties_first_is_named_with_its_days(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_empties_by_the_month())
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "20 days to renewal; pace: runs out before renewal (monthly)" in said
    item = _quota_json_summary(capsys)[1]["providers"]["opencodeGo"]
    assert item["window"] == "monthly" and item["days"] == 20 and item["used"] == 62.0
    assert item["runs_out"] is True and item["ask"] is True
    assert _quota_json(capsys, "opencode")[1]["ask"] is True


@pytest.mark.parametrize("language, question", [
    ("en", "claude: 60% of the week used, 4 days left. Divide what remains, about 10% a day, "
           "or run until it is gone?"),
    ("it", "claude: usato 60% della settimana, mancano 4 giorni. Dividere quello che resta, "
           "circa 10% al giorno, o andare finché ce n'è?"),
])
def test_the_question_comes_ready_with_its_two_commands(world, capsys, monkeypatch, language, question):
    from nexgen_core import i18n

    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(60, RESET_THREE_DAYS)))
    i18n.set_language(language)
    ready = question + "\nnexgen orca quota claude --pace daily\nnexgen orca quota claude --pace free"
    assert ready in _run(capsys, "orca", "quota")[1]
    assert _quota_json_summary(capsys)[1]["providers"]["claude"]["question"] == ready
    assert _quota_json(capsys, "claude")[1]["question"] == ready
    assert _run(capsys, "orca", "quota", "claude", "--pace", "free")[0] == 0
    assert "--pace" not in _run(capsys, "orca", "quota")[1]
    assert "question" not in _quota_json(capsys, "claude")[1]


def test_a_plan_with_no_reading_at_all_is_left_out_of_the_text(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits={**_plan(), "kimi": None, "gemini": {"status": "error"}})
    said = _run(capsys, "orca", "quota")[1]
    assert "claude" in said and "kimi" not in said and "gemini" not in said
    providers = _quota_json_summary(capsys)[1]["providers"]
    assert providers["kimi"]["known"] is False and providers["gemini"]["known"] is False
    world.set(limits={"kimi": None})
    nothing, way_out = _run(capsys, "orca", "quota")[1].splitlines()
    assert nothing == "Quota unknown: Orca has no reading for any plan." and "does not mean" in way_out


@pytest.mark.parametrize("used, runs_out, ask, pace", [
    (60, True, True, "runs out before renewal"),
    (20, False, False, "reaches renewal"),
])
def test_the_summary_prepares_the_question(world, capsys, monkeypatch, used, runs_out, ask, pace):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(used, RESET_THREE_DAYS)))
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "state to ask" in said and "4 days to renewal" in said and pace in said
    code, answer = _quota_json_summary(capsys)
    item = answer["providers"]["claude"]
    assert code == 0 and answer["ask"] is ask
    assert item["state"] == "ask" and item["ask"] is ask and item["days"] == 4
    assert item["runs_out"] is runs_out and item["pace"] == ("runs_out" if runs_out else "lasts")
    assert item["used"] == float(used) and item["windows"]["weekly"] == float(used)


def test_a_millisecond_reset_time_from_real_orca_is_read(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    weekly = _window(60, int(datetime(2026, 12, 29, 11, tzinfo=timezone.utc).timestamp() * 1000))
    session = _window(10, int(datetime(2026, 12, 25, 21, tzinfo=timezone.utc).timestamp() * 1000), 300)
    world.set(limits=_plan(weekly=weekly, session=session))
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "state to ask" in said and "weekly 60%" in said and "2026-12-29" in said
    code, answer = _quota_json_summary(capsys)
    assert code == 0 and answer["ask"] is True
    assert answer["providers"]["claude"]["days"] == 4 and answer["providers"]["claude"]["runs_out"] is True


def test_after_free_ask_is_false_even_at_ninety(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(90, RESET_THREE_DAYS)))
    code, said = _run(capsys, "orca", "quota", "claude", "--pace", "free")
    assert code == 0 and said == "claude has quota (session 10%, weekly 90%).\n"
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["state"] == "free" and answer["ask"] is False
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "free" in said and "today's cap" not in said
    code, answer = _quota_json_summary(capsys)
    assert code == 0 and answer["ask"] is False and answer["providers"]["claude"]["state"] == "free"
    assert answer["providers"]["claude"]["ask"] is False and "cap" not in answer["providers"]["claude"]


def test_too_early_to_tell_is_not_a_question(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(50, "2027-01-01T05:00:00Z")))
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "too early to tell" in said
    code, answer = _quota_json_summary(capsys)
    item = answer["providers"]["claude"]
    assert item["ask"] is False and item["runs_out"] is None and item["pace"] == "too_early"
    assert answer["ask"] is False


def test_summary_drops_a_window_without_reset_and_keeps_the_good_week(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plans(claude={"session": {"usedPercent": 10}, "weekly": _window(44)}))
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "unknown" not in said.lower() and "44" in said and "2026-12-29" in said
    assert "session" not in said and "4 days to renewal" in said
    code, answer = _quota_json_summary(capsys)
    item = answer["providers"]["claude"]
    assert item["known"] is True and item["windows"] == {"weekly": 44.0} and item["renews"] == {"weekly": "2026-12-29"}


def test_summary_drops_a_stale_session_and_keeps_the_good_week(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    stale = _window(10, "2026-12-25T10:00:00Z", 300)
    world.set(limits=_plans(claude={"session": stale, "weekly": _window(44)}))
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "unknown" not in said.lower() and "44" in said and "session" not in said


def test_summary_is_unknown_only_when_no_long_window_is_readable(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plans(claude={"session": _window(10, "2026-12-25T21:00:00Z", 300),
                                    "weekly": _window(44, "2026-12-20T01:00:00Z")}))
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "unknown" in said.lower() and "full" not in said.lower() and "free" not in said.lower()
    code, answer = _quota_json_summary(capsys)
    assert answer["providers"]["claude"]["known"] is False and answer["providers"]["claude"]["ask"] is False
    world.set()
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "unknown" in said.lower()


def test_the_summary_shows_divided_state_used_renewal_cap_and_left(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    world.set(limits=_plan(weekly=_window(44)))
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "claude: state divided" in said and "44" in said and "2026-12-29" in said
    assert "today's cap 50.5%; 6.5% left today" in said and "4 days to renewal" in said
    code, answer = _quota_json_summary(capsys)
    assert code == 0 and answer["providers"]["claude"]["known"] is True
    item = answer["providers"]["claude"]
    assert item["state"] == "daily" and item["ask"] is False and item["windows"]["weekly"] == 44.0
    assert item["days"] == 4 and item["cap"] == 50.5 and item["left"] == 6.5 and item["used"] == 44.0


def test_orca_not_answering_behaves_as_before_with_pace(world, capsys, monkeypatch):
    from nexgen_core.cli import main
    _rome_clock(monkeypatch, 12, 25)
    world.set()
    assert main(["orca", "quota", "claude", "--pace", "daily"]) == 0
    said = capsys.readouterr()
    assert said.out == "" and "unknown" in said.err
    assert main(["orca", "quota", "claude", "--missing"]) == 1
    said = capsys.readouterr()
    assert said.out == "" and "unknown" in said.err
    assert main(["orca", "quota", "claude", "--pace", "free"]) == 0
    capsys.readouterr()
    assert main(["orca", "quota", "claude", "--missing"]) == 1
    assert "unknown" in capsys.readouterr().err


def test_a_pace_recorded_without_orca_takes_its_window_later(world, capsys, monkeypatch):
    from nexgen_core.cli import main
    _rome_clock(monkeypatch, 12, 25)
    world.set()
    assert main(["orca", "quota", "claude", "--pace", "daily"]) == 0
    capsys.readouterr()
    world.set(limits=_plan(weekly=_window(34)))
    code, answer = _quota_json(capsys, "claude")
    assert code == 0 and answer["state"] == "daily" and answer["daily"]["cap"] == 50.5


def test_a_damaged_state_file_is_said_and_reading_restarts_today(world, capsys, monkeypatch):
    from nexgen_core.cli import main
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(12)))
    path = orca_pace.state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    assert main(["orca", "quota", "claude"]) == 0
    said = capsys.readouterr()
    assert "state" in said.err.lower()
    assert main(["orca", "quota", "claude", "--pace", "daily"]) == 0
    capsys.readouterr()
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["plans"]["claude"]["windows"]["weekly"]["start"] == 12.0


def test_bad_days_off_is_a_clear_error(world, capsys, monkeypatch):
    from nexgen_core.cli import main
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(12)))
    assert main(["orca", "quota", "claude", "--pace", "daily", "--days-off", "not-a-date"]) == 2
    assert "2026-12-28" in capsys.readouterr().err


def test_dst_inside_the_window_counts_dates_not_hours():
    today = datetime(2026, 10, 24, 12, 0)
    reset = datetime(2026, 10, 27, 2, 0)
    assert orca_pace.days_to_reset(today, reset, []) == 3


def test_the_tightest_long_window_decides(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(34), monthly=_window(34, "2027-01-01T01:00:00Z", 43200)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    world.set(limits=_plan(weekly=_window(44), monthly=_window(44, "2027-01-01T01:00:00Z", 43200)))
    code, answer = _quota_json(capsys, "claude")
    assert code == 1 and answer["daily"]["window"] == "monthly" and round(answer["daily"]["cap"], 2) == 43.43


def test_a_start_already_beyond_the_keep_is_no(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plan(weekly=_window(80)))
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily", "--keep", "26")[0] == 1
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
    assert _run(capsys, "orca", "quota", "claude", "--pace", "daily")[0] == 0
    i18n.set_language("it")
    world.set(limits=_plan(weekly=_window(51)))
    code, said = _run(capsys, "orca", "quota", "claude")
    assert code == 1
    assert "parte di oggi" in said.lower() and "50,5" in said and "51%" in said and "67%" in said
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "diviso" in said and "giorni al rinnovo" in said and "tetto di oggi" in said
    assert _run(capsys, "orca", "quota", "claude", "--pace", "free")[0] == 0
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "libero" in said
    path = orca_pace.state_path()
    stored = json.loads(path.read_text(encoding="utf-8"))
    stored["plans"].pop("claude")
    path.write_text(json.dumps(stored), encoding="utf-8")
    code, said = _run(capsys, "orca", "quota")
    assert code == 0 and "da chiedere" in said


def test_uninstall_takes_the_quota_answers_with_it():
    from nexgen_core import uninstall

    assert "orca-quota.json" in uninstall.STATE_NAMES


def test_an_unknown_quota_says_what_to_do_about_it(world, capsys):
    """One plan and the summary: unknown is neither used up nor available, and the line names the way out."""
    from nexgen_core.cli import main

    world.set(limits={"claude": None})
    assert main(["orca", "quota", "claude"]) == 0
    one = capsys.readouterr().err
    summary = _run(capsys, "orca", "quota")[1]
    world.set()  # Orca does not answer at all
    silent = _run(capsys, "orca", "quota")[1]
    for said in (one, summary, silent):
        assert "does not mean" in said and "Orca" in said and "nexgen orca quota" in said


def test_a_readable_quota_carries_no_advice(world, capsys, monkeypatch):
    _rome_clock(monkeypatch, 12, 25)
    world.set(limits=_plans(claude={"weekly": _window(44)}))
    assert "does not mean" not in _run(capsys, "orca", "quota", "claude")[1]
    assert "does not mean" not in _run(capsys, "orca", "quota")[1]
