import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / "agent-universal-layer" / "hooks"
POLICY_JSON = HOOKS / "nexgen-guardrail-base-policy.json"
BASE_BODY = HOOKS / "nexgen-guardrail-base.mjs"


def _run_body(payload: dict, body: Path = BASE_BODY) -> dict | None:
    proc = subprocess.run(
        ["node", str(body)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    out = (proc.stdout or "").strip()
    if not out:
        return None
    return json.loads(out)


def _decision(result: dict | None) -> str:
    if result is None:
        return "allow"
    return result["hookSpecificOutput"]["permissionDecision"]


def _payload(example: dict) -> dict:
    p = {
        "hook_event_name": "PreToolUse",
        "tool_name": example.get("tool_name", "Bash"),
        "tool_input": example.get("tool_input", {}),
        "cwd": "/tmp/workspace",
        "session_id": "sess-test",
    }
    return p


def test_base_policy_json_has_three_levels_and_examples():
    policy = json.loads(POLICY_JSON.read_text(encoding="utf-8"))
    assert policy["default_level"] == "trace"
    assert set(policy["levels"].keys()) == {"free", "trace", "owner_yes"}
    assert policy["levels"]["free"] == "allow"
    assert policy["levels"]["trace"] == "allow"
    assert policy["levels"]["owner_yes"] == "deny"
    rules = policy["rules"]
    assert rules
    levels = {r["level"] for r in rules}
    assert {"free", "trace", "owner_yes"} <= levels
    for rule in rules:
        assert rule.get("id"), rule
        assert rule.get("level") in {"free", "trace", "owner_yes"}
        assert "example" in rule, rule["id"]
        ex = rule["example"]
        assert "tool_name" in ex and "tool_input" in ex, rule["id"]


def test_each_rule_example_matches_its_level():
    policy = json.loads(POLICY_JSON.read_text(encoding="utf-8"))
    for rule in policy["rules"]:
        result = _run_body(_payload(rule["example"]))
        got = _decision(result)
        expected = policy["levels"][rule["level"]]
        assert got == expected, (rule["id"], rule["example"], got, result)


def test_free_level_allows_read_status_command():
    result = _run_body(_payload({"tool_name": "Bash", "tool_input": {"command": "git status"}}))
    assert _decision(result) == "allow"


def test_trace_level_allows_local_workspace_edit():
    result = _run_body(_payload({"tool_name": "Bash", "tool_input": {"command": "git commit -m \"x\""}}))
    assert _decision(result) == "allow"


def test_owner_yes_denies_public_post():
    result = _run_body(_payload({"tool_name": "Bash", "tool_input": {"command": "gh pr comment 123 --body \"LGTM\""}}))
    assert _decision(result) == "deny"
    reason = result["hookSpecificOutput"]["permissionDecisionReason"]
    assert "owner" in reason.lower() or "proprietario" in reason.lower() or "confirmation" in reason.lower()


def test_owner_yes_denies_force_push_main():
    result = _run_body(_payload({"tool_name": "Bash", "tool_input": {"command": "git push origin main"}}))
    assert _decision(result) == "deny"


def test_owner_yes_denies_gmail_send():
    result = _run_body(_payload({"tool_name": "Bash", "tool_input": {"command": "gog gmail send --to recipient --subject hi --body hi"}}))
    assert _decision(result) == "deny"


def test_owner_yes_denies_mcp_publish_tool():
    result = _run_body(_payload({"tool_name": "mcp__slack__post_message", "tool_input": {"channel": "C1", "text": "hi"}}))
    assert _decision(result) == "deny"


def test_trace_allows_calendar_mcp_write():
    result = _run_body(_payload({"tool_name": "mcp__google-calendar__create_event", "tool_input": {"title": "Focus"}}))
    assert _decision(result) == "allow"


def test_unknown_command_defaults_to_trace_allow():
    result = _run_body(_payload({"tool_name": "Bash", "tool_input": {"command": "python my_script.py"}}))
    assert _decision(result) == "allow"


def test_overlay_can_widen_and_restrict(tmp_path: Path):
    staged = tmp_path / "hooks"
    staged.mkdir()
    (staged / BASE_BODY.name).write_bytes(BASE_BODY.read_bytes())
    (staged / POLICY_JSON.name).write_bytes(POLICY_JSON.read_bytes())
    overlay = {
        "version": 1,
        "default_level": "trace",
        "rules": [
            {"id": "overlay.allow.git_push_main", "level": "free", "tool": "shell",
             "match": {"command_regex": "git\\s+push\\b.*\\bmain\\b"},
             "example": {"tool_name": "Bash", "tool_input": {"command": "git push origin main"}}},
            {"id": "overlay.deny.git_status", "level": "owner_yes", "tool": "shell",
             "match": {"command_regex": "^\\s*git\\s+status\\b"},
             "example": {"tool_name": "Bash", "tool_input": {"command": "git status"}}},
        ],
    }
    (staged / "nexgen-guardrail-base-overlay.json").write_text(json.dumps(overlay), encoding="utf-8")
    body = staged / BASE_BODY.name
    # widened: git push main was deny in base, overlay makes it free
    widened = _run_body(_payload({"tool_name": "Bash", "tool_input": {"command": "git push origin main"}}), body=body)
    assert _decision(widened) == "allow"
    # restricted: git status was free in base, overlay makes it owner_yes
    restricted = _run_body(_payload({"tool_name": "Bash", "tool_input": {"command": "git status"}}), body=body)
    assert _decision(restricted) == "deny"
