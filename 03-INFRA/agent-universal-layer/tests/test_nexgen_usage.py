"""`nexgen usage`: what this machine spent, per provider, and never a number it did not read.

OpenClaw's `/usage cost` sums its own session logs, so an agent on a subscription
reads as $0 and the flat lane that was paid for is invisible. The engine's answer
is the readings it already owns, grouped by provider, and a lane it cannot read
says so instead of showing a zero. Every source here is a file in `tmp_path`.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n, usage  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.usage import Provider, Window  # noqa: E402 - sys.path shim for cloned checkout

#: One hour ago: the readers walk files by their last write, so a moment in the
#: future would exclude every file this test writes now.
NOW = time.time() - 3600.0


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def codex_reading(home: Path, *, used: float, window_minutes: int, read_at: float) -> Path:
    """A Codex session carrying one rate-limit line, stamped with the moment it was written."""
    sessions = home / ".codex" / "sessions" / "2026" / "11" / "14"
    sessions.mkdir(parents=True, exist_ok=True)
    path = sessions / "rollout-1.jsonl"
    path.write_text(
        json.dumps({
            "timestamp": datetime.fromtimestamp(read_at).astimezone().isoformat(timespec="seconds"),
            "payload": {"rate_limits": {
                "primary": {"used_percent": used, "window_minutes": window_minutes},
                "secondary": None,
            }},
        }) + "\n",
        encoding="utf-8",
    )
    return path


def antigravity_log(home: Path, *, used: float, read_at: float) -> Path:
    """An Antigravity quota log in the format its extension writes, stamped `read_at`."""
    folder = home / "AppData" / "Roaming" / "Antigravity IDE" / "logs" / "session1"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "8-Antigravity Quota.log"
    stamp = datetime.fromtimestamp(read_at).astimezone().isoformat(timespec="seconds")
    body = {
        "prompt_credits": {
            "available": int(50000 * (1 - used / 100.0)),
            "monthly": 50000,
            "used_percentage": used,
        },
        "timestamp": stamp,
    }
    path.write_text(
        f"{stamp} DEBUG [AGQ][Extension] Quota update received: {json.dumps(body)}\n",
        encoding="utf-8",
    )
    return path


def by_name(reading: usage.Usage) -> dict[str, Provider]:
    return {provider.name: provider for provider in reading.providers}


def line_of(reading: usage.Usage, name: str) -> str:
    return next(line for line in reading.lines if line.startswith(f"{name}:"))


# ------------------------------------------------------------------ what it reads


def test_claude_reports_the_tokens_it_wrote_and_that_the_plan_limit_is_not_here(tmp_path):
    projects = tmp_path / ".claude" / "projects" / "one"
    projects.mkdir(parents=True)
    stamp = datetime.fromtimestamp(NOW - 60).astimezone().isoformat(timespec="seconds")
    (projects / "session.jsonl").write_text(
        json.dumps({
            "timestamp": stamp,
            "message": {"id": "msg_1", "usage": {"input_tokens": 100, "output_tokens": 50}},
        }) + "\n",
        encoding="utf-8",
    )

    line = line_of(usage.build(home=tmp_path, now=NOW), "Claude Code")

    assert "150 tokens in the last 5h" in line
    assert "the plan's limit is not readable on this machine" in line


def test_no_claude_transcript_is_a_sentence_not_a_zero(tmp_path):
    line = line_of(usage.build(home=tmp_path, now=NOW), "Claude Code")

    assert line.startswith("Claude Code: ")
    assert "tokens in the last" not in line


def test_codex_repeats_the_percentage_its_own_event_carries(tmp_path):
    sessions = tmp_path / ".codex" / "sessions" / "2026" / "10" / "24"
    sessions.mkdir(parents=True)
    (sessions / "rollout-1.jsonl").write_text(
        json.dumps({"payload": {"rate_limits": {
            "primary": {"used_percent": 42.0, "window_minutes": 300, "resets_at": int(NOW) + 600},
            "secondary": {"used_percent": 71.0, "window_minutes": 10080},
        }}}) + "\n",
        encoding="utf-8",
    )

    line = line_of(usage.build(home=tmp_path, now=NOW), "Codex")

    assert "42% of the 5h window used" in line
    assert "71% of the 7d window used" in line


def test_antigravity_with_no_log_is_not_measured(tmp_path):
    assert line_of(usage.build(home=tmp_path, now=NOW), "Antigravity").startswith("Antigravity: ")


def test_codex_prints_the_age_of_the_percentage_it_read(tmp_path):
    codex_reading(tmp_path, used=42.0, window_minutes=300, read_at=NOW - 240)

    line = line_of(usage.build(home=tmp_path, now=NOW), "Codex")

    assert line == "Codex: 42% of the 5h window used, read 4m ago"


def test_a_codex_reading_older_than_its_window_is_not_shown_as_current(tmp_path):
    """A 5h window read six hours ago has reset: the number describes nothing."""
    codex_reading(tmp_path, used=42.0, window_minutes=300, read_at=NOW - 6 * 3600)

    line = line_of(usage.build(home=tmp_path, now=NOW), "Codex")

    assert line == "Codex: the 5h reading is 6h 00m old, too old to say what is left"
    assert "42%" not in line


def test_antigravity_prints_the_age_of_the_percentage_it_read(tmp_path):
    antigravity_log(tmp_path, used=85.0, read_at=NOW - 3600)

    line = line_of(usage.build(home=tmp_path, now=NOW), "Antigravity")

    assert line == "Antigravity: 85% of the 30d window used, read 1h 00m ago"


def test_an_antigravity_reading_written_this_morning_still_counts(tmp_path):
    """The day's limit must not throw away a reading a few hours old."""
    antigravity_log(tmp_path, used=85.0, read_at=NOW - 23 * 3600)

    line = line_of(usage.build(home=tmp_path, now=NOW), "Antigravity")

    assert line == "Antigravity: 85% of the 30d window used, read 23h 00m ago"


def test_an_antigravity_reading_older_than_a_day_is_not_shown_as_current(tmp_path):
    """Inside its 30d window and still too old: the log only moves while the IDE runs."""
    antigravity_log(tmp_path, used=99.0, read_at=NOW - 25 * 3600)

    line = line_of(usage.build(home=tmp_path, now=NOW), "Antigravity")

    assert line == "Antigravity: the 30d reading is 1d 1h old, too old to say what is left"
    assert "99%" not in line


# -------------------------------------------------------------------- the shape


def test_the_json_carries_the_providers_and_the_lines_the_chat_shows(tmp_path):
    codex_reading(tmp_path, used=42.0, window_minutes=300, read_at=NOW - 240)

    payload = json.loads(json.dumps(usage.build(home=tmp_path, now=NOW).to_dict()))

    codex = next(provider for provider in payload["providers"] if provider["name"] == "Codex")
    assert codex["windows"][0]["window"] == "5h"
    assert codex["windows"][0]["used"] == 42.0
    assert codex["windows"][0]["unit"] == "percent"
    assert payload["lines"] == usage.build(home=tmp_path, now=NOW).lines
    assert payload["read_at"].startswith("20")


def test_the_json_carries_the_age_and_the_state_of_each_reading(tmp_path):
    """A stale percentage must be told apart from a fresh one outside the text renderer too.

    The human line says how old a reading is and drops one declared too old; a
    script reading `--json` has to be able to make the same call, and the ISO
    moment is the same one `nexgen quota` writes.
    """
    read_at = NOW - 25 * 3600
    antigravity_log(tmp_path, used=99.0, read_at=read_at)

    window = json.loads(json.dumps(usage.build(home=tmp_path, now=NOW).to_dict()))[
        "providers"
    ][-1]["windows"][0]

    assert window["state"] == "stale"
    assert window["read_at"] == datetime.fromtimestamp(read_at).isoformat(timespec="seconds")
    assert window["used"] == 99.0


def test_every_known_lane_answers_even_when_it_cannot_be_read(tmp_path):
    """A chat that asks must get one line per provider it could have read, never silence."""
    names = [line.split(":", 1)[0] for line in usage.build(home=tmp_path, now=NOW).lines]

    assert names == ["Claude Code", "Codex", "Antigravity"]


def test_a_window_with_no_number_is_a_sentence_and_never_a_zero():
    assert usage.render_window(Window(label="5h", used=None, unit="percent")) == "not measured"
    assert usage.render_window(Window(label="5h", used=1.0)) == "not measured"


def test_a_provider_with_no_window_prints_its_reason():
    assert usage.render_provider(Provider(name="Codex", note="no reading")) == "Codex: no reading"


def test_a_stale_window_with_no_moment_cannot_claim_an_age():
    window = Window(label="30d", used=99.0, unit="percent", state="stale")

    assert usage.render_window(window, NOW) == "not measured"


def test_the_quantity_is_written_once_by_the_engine():
    """The chat forwards these lines, so they carry their own unit and rounding."""
    assert usage.render_window(Window(label="5h", used=1234, unit="tokens")) == "1,234 tokens in the last 5h"
    assert usage.render_window(Window(label="7d", used=71.25, unit="percent")) == "71.2% of the 7d window used"


# ------------------------------------------------------------------- the command


def test_the_usage_verb_prints_its_lines(tmp_path, monkeypatch, capsys):
    from nexgen_core.cli import tool_cmds

    monkeypatch.setattr(usage, "build", lambda: usage.Usage(
        read_at=NOW, providers=(Provider(name="Codex", windows=(Window("30d", 2.0, "percent"),)),),
    ))

    assert tool_cmds.cmd_usage(type("Args", (), {"json": False})()) == 0
    assert capsys.readouterr().out.strip() == "Codex: 2% of the 30d window used"


def test_the_usage_verb_prints_json_when_asked(tmp_path, monkeypatch, capsys):
    from nexgen_core.cli import tool_cmds

    monkeypatch.setattr(usage, "build", lambda: usage.Usage(
        read_at=NOW, providers=(Provider(name="Codex", windows=(Window("30d", 2.0, "percent"),)),),
    ))

    assert tool_cmds.cmd_usage(type("Args", (), {"json": True})()) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["lines"] == ["Codex: 2% of the 30d window used"]


def test_the_parser_exposes_usage_with_json():
    from nexgen_core.cli import build_parser

    args = build_parser().parse_args(["usage", "--json"])

    assert args.command == "usage"
    assert args.json is True
