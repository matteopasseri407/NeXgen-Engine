"""The command line of `skills update` and `mcp update`: the verb, its hidden `bump` alias, JSON on every path."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core import thirdparty_summary as summary  # noqa: E402
from nexgen_core import thirdparty_update  # noqa: E402
from nexgen_core.cli import _run_cli  # noqa: E402


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


@pytest.fixture
def calls(monkeypatch):
    """Replaces the run with a recorder, so the command line is tested without a machine behind it."""
    seen: list[dict] = []

    def fake(**kwargs):
        seen.append(kwargs)
        run = summary.empty(1000.0)
        run["updated"] = [{"name": "x", "kind": kwargs["scope"], "from": "1.0.0", "to": "1.0.1"}]
        return run

    monkeypatch.setattr(thirdparty_update, "run_update", fake)
    return seen


def test_update_runs_the_core_with_what_was_typed(calls, capsys):
    assert _run_cli(["mcp", "update", "a", "b", "--check", "--approve", "c", "--approve", "d", "--by", "Giulia"]) == 0
    assert calls == [{"scope": "mcp", "names": ("a", "b"), "approve": ("c", "d"), "by": "Giulia", "check": True}]
    assert "Updated (1)" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [["skill", "update"], ["skills", "update"], ["skills", "bump"], ["skill", "bump"]])
def test_both_spellings_and_the_old_bump_alias_do_the_same(calls, argv):
    assert _run_cli(argv) == 0
    assert calls == [{"scope": "skill", "names": (), "approve": (), "by": None, "check": False}]


def test_mcp_bump_is_the_same_command_as_mcp_update(calls):
    assert _run_cli(["mcp", "bump"]) == 0
    assert calls[0]["scope"] == "mcp"


def test_json_is_the_whole_of_stdout(calls, capsys):
    assert _run_cli(["skills", "update", "--check", "--json"]) == 0
    out = capsys.readouterr().out
    data = json.loads(out)
    assert set(data) >= {"ok", "checked_at", "updated", "waiting", "retired", "unchanged", "rolled_back", "published"}


def test_a_name_nobody_declared_is_valid_json_and_exit_2(monkeypatch, capsys):
    def boom(**_kw):
        raise ValueError("No third-party item called 'nope' is declared on this machine.")

    monkeypatch.setattr(thirdparty_update, "run_update", boom)
    assert _run_cli(["mcp", "update", "--approve", "nope", "--json"]) == 2
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False and "nope" in data["notes"][0]


def test_a_crash_is_valid_json_not_a_traceback(monkeypatch, capsys):
    def boom(**_kw):
        raise RuntimeError("the network went away")

    monkeypatch.setattr(thirdparty_update, "run_update", boom)
    assert _run_cli(["skills", "update", "--json"]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out)["notes"] == ["RuntimeError: the network went away"]
    assert "Traceback" not in captured.err


def test_what_the_core_prints_goes_to_stderr_in_json_mode(monkeypatch, capsys):
    def chatty(**_kw):
        print("Trying the new versions before keeping them: srv")
        return summary.empty(1000.0)

    monkeypatch.setattr(thirdparty_update, "run_update", chatty)
    _run_cli(["mcp", "update", "--json"])
    captured = capsys.readouterr()
    json.loads(captured.out)
    assert "Trying the new versions" in captured.err


def test_the_help_offers_update_and_hides_bump(capsys):
    with pytest.raises(SystemExit):
        _run_cli(["skills", "--help"])
    help_text = capsys.readouterr().out
    assert "update" in help_text and "bump" not in help_text
    with pytest.raises(SystemExit):
        _run_cli(["mcp", "--help"])
    help_text = capsys.readouterr().out
    assert "update" in help_text and "bump" not in help_text


def test_a_failed_run_exits_1_and_a_put_back_item_is_a_failure(monkeypatch, capsys):
    def back(**_kw):
        run = summary.empty(1000.0)
        run["rolled_back"] = [{"name": "x", "kind": "mcp", "reason": "it did not start"}]
        return run

    monkeypatch.setattr(thirdparty_update, "run_update", back)
    assert _run_cli(["mcp", "update"]) == 1
    assert "it did not start" in capsys.readouterr().out


def test_undo_goes_to_its_own_core_and_prints_the_same_summary(monkeypatch, capsys):
    from nexgen_core import thirdparty_undo

    seen: list[dict] = []

    def fake(**kwargs):
        seen.append(kwargs)
        run = summary.empty(1000.0)
        run["updated"] = [{"name": "x", "kind": "mcp", "from": "1.0.1", "to": "1.0.0", "undo": True}]
        return run

    monkeypatch.setattr(thirdparty_undo, "run_undo", fake)
    assert _run_cli(["mcp", "update", "--undo", "x", "--json"]) == 0
    assert seen == [{"scope": "mcp", "names": ("x",)}]
    assert json.loads(capsys.readouterr().out)["updated"][0]["undo"] is True


def test_show_prints_what_would_change_as_lines_or_json(monkeypatch, capsys):
    from nexgen_core import thirdparty_show

    info = {"ok": True, "name": "demo", "kind": "skill", "tier": "hold", "from": "a", "to": "b", "reason": "r",
            "reasons": [], "approvable": True, "files": [{"path": "SKILL.md", "added": 1, "removed": 0}],
            "lines_added": 1, "lines_removed": 0, "diff": "+x", "truncated": False, "notes": [],
            "command": "nexgen skills update --approve demo"}
    seen: list[dict] = []
    monkeypatch.setattr(thirdparty_show, "show", lambda **kw: seen.append(kw) or info)
    assert _run_cli(["skills", "update", "--show", "demo"]) == 0
    assert seen == [{"scope": "skill", "name": "demo"}]
    assert "SKILL.md" in capsys.readouterr().out
    assert _run_cli(["skills", "update", "--show", "demo", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["files"][0]["path"] == "SKILL.md"


def test_show_of_a_name_nobody_declared_is_json_with_exit_2(monkeypatch, capsys):
    from nexgen_core import thirdparty_show

    def nobody(**_kw):
        raise ValueError("Nothing is waiting for 'nope'.")

    monkeypatch.setattr(thirdparty_show, "show", nobody)
    assert _run_cli(["mcp", "update", "--show", "nope", "--json"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_the_shipped_doctor_skill_teaches_a_bot_the_update_commands():
    skill = (Path(__file__).resolve().parents[1] / "skills" / "nexgen-doctor" / "SKILL.md").read_text(encoding="utf-8")
    for line in ("nexgen skills update --check --json", "nexgen mcp update --check --json",
                 "--show <name>", "--approve <name>"):
        assert line in skill
    assert "explicit yes" in skill
