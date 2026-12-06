"""The fallback policy: what the owner declares, where it lands, and what a person reads.

Every fixture is built under `tmp_path`: a `quota.yaml` with its `failover:`
section. The engine never touches the home it runs on in these tests, and the
policy is asserted from what `nexgen quota` would actually do with it.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from nexgen_core import i18n, quota, quota_policy

#: One frozen moment, computed rather than written: a literal epoch is a long number a
#: leak scan cannot tell from an identifier, and this fixture is about a reading, not a time.
WHEN = "2026-10-23T11:21:43.532Z"
NOW = datetime(2026, 10, 23, 11, 21, 43, tzinfo=timezone.utc).timestamp() + 0.532
RESETS_AT = int(NOW) + 3600

QUOTA_YAML = ("limits:\n  opencode-go:\n    5h: 12.0\n"
              "failover:\n"
              "  chain:\n"
              "    - anthropic/claude-opus-5-5\n"
              "    - openai/gpt-6-luna\n"
              "  agents:\n"
              "    capo:\n"
              "      - openai/gpt-6-luna\n")


@pytest.fixture(autouse=True)
def _english_notes():
    """Pin the source language: the sentences are asserted below."""
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def quota_file(home: Path, text: str = QUOTA_YAML) -> Path:
    """The `quota.yaml` the engine reads: one file for the ceilings and the policy."""
    path = home / "KnowledgeVault" / "03-INFRA" / "agent-universal-layer" / "quota.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path






# ------------------------------------------------------------------- the policy


def test_a_machine_with_no_file_declares_nothing_and_says_nothing(tmp_path):
    policy, notes = quota_policy.load(tmp_path)

    assert policy.declared is False
    assert policy.chain == () and policy.agents == {}
    assert notes == []


def test_the_shared_chain_and_the_agent_one_are_read_side_by_side(tmp_path):
    quota_file(tmp_path)

    policy, notes = quota_policy.load(tmp_path)

    assert notes == []
    assert policy.chain == ("anthropic/claude-opus-5-5", "openai/gpt-6-luna")
    assert policy.for_agent("capo") == ("openai/gpt-6-luna",)
    assert policy.for_agent("main") == policy.chain


def test_a_ref_that_is_not_provider_slash_model_is_named_and_dropped(tmp_path):
    quota_file(tmp_path, "failover:\n  chain:\n    - claude-opus\n    - 'anthropic/claude opus'\n    - openai/gpt-6-luna\n")

    policy, notes = quota_policy.load(tmp_path)

    assert policy.chain == ("openai/gpt-6-luna",)
    assert sum("is not written as 'provider/model'" in note for note in notes) == 2


def test_the_line_between_being_fine_and_being_spent_is_the_owners(tmp_path):
    quota_file(tmp_path, "failover:\n  block_at: 90\n  chain:\n    - openai/gpt-6-luna\n")

    policy, _notes = quota_policy.load(tmp_path)

    assert policy.block_at == 90.0


def test_a_line_that_is_not_a_percentage_falls_back_to_the_shipped_one(tmp_path):
    quota_file(tmp_path, "failover:\n  block_at: 'quasi'\n  chain:\n    - openai/gpt-6-luna\n")

    policy, notes = quota_policy.load(tmp_path)

    assert policy.block_at == quota_policy.DEFAULT_BLOCK_AT
    assert any("not a percentage between 0 and 100" in note for note in notes)


def test_the_reading_age_is_declared_in_minutes_and_stored_in_seconds(tmp_path):
    quota_file(tmp_path, "failover:\n  state_max_age_minutes: 45\n  chain:\n    - openai/gpt-6-luna\n")

    policy, _notes = quota_policy.load(tmp_path)

    assert policy.state_max_age_seconds == 45 * 60


def test_the_shipped_line_is_the_urgent_alert_band():
    """One owner for what "high" means: the plan that raises the loudest alert is the one about to stop."""
    assert quota_policy.DEFAULT_BLOCK_AT == quota.ALERT_AT[-1]


def test_an_unreadable_policy_costs_the_policy_and_never_the_command(tmp_path):
    path = quota_file(tmp_path, "failover: [not: a: map\n")

    policy, notes = quota_policy.load(tmp_path)

    assert policy.declared is False
    assert len(notes) == 1 and "cannot be read" in notes[0]
    assert path.is_file()


def test_the_policy_is_the_file_the_ceilings_already_live_in(tmp_path):
    quota_file(tmp_path)

    assert quota_policy.path(tmp_path) == quota.limits_path(tmp_path)
    limits, notes = quota.load_limits(quota.limits_path(tmp_path))
    assert limits == {"opencode-go": {"5h": 12.0}} and notes == []


def test_a_row_hands_over_to_the_first_model_that_runs_elsewhere():
    chain = ("anthropic/claude-opus-5-5", "opencode-go/deepseek-v4-pro")

    assert quota_policy.handover_to(chain, "opencode-go") == "anthropic/claude-opus-5-5"
    assert quota_policy.handover_to(chain, "anthropic") == "opencode-go/deepseek-v4-pro"
    assert quota_policy.handover_to(("opencode-go/deepseek-v4-pro",), "opencode-go") == "opencode-go/deepseek-v4-pro"
    assert quota_policy.handover_to((), "openai") == ""


# ------------------------------------------------------------- the configuration


def a_policy(**overrides) -> quota_policy.Failover:
    base = {"chain": ("anthropic/claude-opus-5-5",), "agents": {"capo": ("openai/gpt-6-luna",)}}
    return quota_policy.Failover(**{**base, **overrides})




























# ------------------------------------------------------------------------ doctor








# ------------------------------------------------------------ the ACP admission


























# ------------------------------------------------------------------------ report


def codex_reading(home: Path, percent: float) -> None:
    """A Codex session carrying one rate-limit line, where Codex writes it."""
    folder = home / ".codex" / "sessions" / "2026" / "10" / "23"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "rollout-2026-10-23.jsonl").write_text(json.dumps({
        "timestamp": WHEN,
        "type": "event_msg",
        "payload": {
            "type": "token_count",
            "rate_limits": {
                "limit_id": "codex",
                "primary": {"used_percent": percent, "window_minutes": 43200, "resets_at": RESETS_AT},
                "secondary": None,
                "credits": {"has_credits": False, "balance": None},
                "plan_type": "free",
            },
        },
    }) + "\n", encoding="utf-8")


def test_a_row_says_what_the_plan_hands_over_to(tmp_path):
    codex_reading(tmp_path, 59.0)
    quota_file(tmp_path)

    report = quota.build_report(home=tmp_path, now=NOW)

    row = next(row for row in report.rows if row.provider_id == "openai")
    assert row.fallback == "anthropic/claude-opus-5-5"
    assert report.lines[0].endswith(", then anthropic/claude-opus-5-5")


def test_a_machine_with_no_policy_shows_no_handover_and_invents_none(tmp_path):
    codex_reading(tmp_path, 59.0)

    report = quota.build_report(home=tmp_path, now=NOW)

    row = next(row for row in report.rows if row.provider_id == "openai")
    assert row.fallback == ""
    assert "then " not in report.lines[0]


def test_the_json_carries_the_provider_id_and_the_handover(tmp_path):
    codex_reading(tmp_path, 59.0)
    quota_file(tmp_path)

    data = quota.build_report(home=tmp_path, now=NOW).to_dict()

    codex_row = next(row for row in data["rows"] if row["provider_id"] == "openai")
    assert codex_row["fallback"] == "anthropic/claude-opus-5-5"
    assert data["lines"][0].endswith(codex_row["fallback"])


def test_a_fallback_line_that_cannot_be_used_is_named_in_the_report(tmp_path):
    """A typo in the policy must reach the person, not vanish into a silent default."""
    codex_reading(tmp_path, 59.0)
    quota_file(tmp_path, "failover:\n  chain:\n    - claude-opus\n    - anthropic/claude-opus-5-5\n")

    report = quota.build_report(home=tmp_path, now=NOW)

    assert any("is not written as 'provider/model'" in note for note in report.notes)
    assert report.lines[-1] == next(note for note in report.notes if "provider/model" in note)


