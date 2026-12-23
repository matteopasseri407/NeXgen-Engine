"""`nexgen orca clean` beyond the workspaces: helpers, idle terminals, missing projects, `--check`.

Orca is the pretend one of `test_nexgen_orca_clean` and the processes are a table the test
writes: closing is replaced, so nothing on this computer is ever signalled.
"""
# ruff: noqa: F811 - the imported fixture is asked for by name, as every test parameter
from __future__ import annotations

import json
import time

import pytest

from nexgen_core import clean_keep, orphan_helpers, process_table
from nexgen_core.cli import main
from nexgen_core.process_table import Entry
from test_nexgen_orca_clean import _by_name, _clean, world  # noqa: F401  (the fixture)

HOUR_MS = 3_600_000


def _orphan_bridge(monkeypatch) -> list[int]:
    """One helper whose parent is gone; returns the list the pretend closing fills."""
    table = [Entry(41_001, 1, "node", ("node", "/srv/engine/mcp-http-bridge.mjs"), time.time() - 3600, True)]
    closed: list[int] = []

    def send(pid: int, force: bool) -> None:
        closed.append(pid)
        table.clear()

    monkeypatch.setattr(process_table, "running", lambda: list(table))
    monkeypatch.setattr(orphan_helpers, "signal_process", send)
    return closed


def _leftovers(world) -> None:
    done = world.workspace("shell")
    workspace = world.answers["worktrees"][-1]["worktreeId"]
    now = time.time() * 1000
    world.set(
        terminals=[{"handle": "term_old", "title": "old one", "worktreeId": workspace, "worktreePath": str(done),
                    "lastOutputAt": now - 30 * HOUR_MS},
                   {"handle": "term_new", "title": "busy", "worktreeId": workspace, "lastOutputAt": now - HOUR_MS}],
        setups=[{"id": "p::gone", "hostId": "local", "setupState": "ready", "displayName": "gone",
                 "path": (world.root / "no-such-folder").as_posix()},
                {"id": "p::here", "hostId": "local", "setupState": "ready", "path": world.main.as_posix()},
                {"id": "p::far", "hostId": "runtime:x", "setupState": "ready", "path": "/srv/elsewhere"}])


def test_the_listing_names_all_four_and_changes_nothing(world, capsys, monkeypatch):
    closed = _orphan_bridge(monkeypatch)
    _leftovers(world)

    code, answer = _clean(capsys)

    assert code == 0 and answer["changed"] is False
    assert _by_name(answer)["shell"][0] == "removable"
    assert [h["pid"] for h in answer["helpers"]] == [41_001]
    assert [(x["handle"], x["hours"]) for x in answer["terminals"]] == [("term_old", 30)]
    assert [p["command"] for p in answer["projects"]] == ['orca project setup-delete --setup "p::gone"']
    assert closed == [] and world.calls("terminal", "close") == [] and world.removed() == []


def test_apply_closes_helpers_but_a_terminal_only_when_asked(world, capsys, monkeypatch):
    closed = _orphan_bridge(monkeypatch)
    _leftovers(world)

    code, answer = _clean(capsys, "--apply")

    assert code == 0 and closed == [41_001] and answer["helpers"][0]["verdict"] == "closed"
    assert world.removed() == ["shell"] and world.calls("terminal", "close") == []
    assert world.calls("project", "setup-delete") == []


def test_apply_with_terminals_closes_the_idle_one_only(world, capsys):
    _leftovers(world)

    code, answer = _clean(capsys, "--apply", "--terminals")

    closes = world.calls("terminal", "close")
    assert code == 0 and [c[c.index("--terminal") + 1] for c in closes] == ["term_old"]
    assert answer["terminals"][0]["verdict"] == "closed"


def test_check_exits_0_only_when_apply_would_remove_something(world, capsys, monkeypatch):
    assert main(["orca", "clean", "--check"]) == 1
    assert capsys.readouterr().out == "workspaces 0, helpers 0, programs 0, idle terminals 0, missing projects 0\n"

    _orphan_bridge(monkeypatch)
    assert main(["orca", "clean", "--check", "--json"]) == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer["dirty"] is True and answer["counts"]["helpers"] == 1


def test_idle_terminals_alone_count_for_check_only_with_terminals(world, capsys):
    world.set(terminals=[{"handle": "term_old", "worktreeId": "repo::elsewhere", "lastOutputAt": 1}])

    assert main(["orca", "clean", "--check"]) == 1
    assert main(["orca", "clean", "--check", "--terminals"]) == 0
    assert world.calls("terminal", "close") == []


def test_check_cannot_be_asked_together_with_apply(world):
    with pytest.raises(SystemExit):
        main(["orca", "clean", "--check", "--apply"])


def test_the_keep_list_holds_back_workspace_helper_terminal_and_project(world, capsys, monkeypatch):
    closed = _orphan_bridge(monkeypatch)
    _leftovers(world)
    keep = clean_keep.keep_file()
    assert keep.is_relative_to(world.root)
    keep.parent.mkdir(parents=True)
    keep.write_text(f"{world.root / 'spaces'}\nmcp-http-bridge\nno-such-folder\n", encoding="utf-8")

    code, answer = _clean(capsys, "--apply", "--terminals")

    assert code == 0 and answer["changed"] is False
    assert _by_name(answer)["shell"] == ("keep", "it is on this machine's keep list")
    assert answer["helpers"] == answer["terminals"] == answer["projects"] == []
    assert closed == [] and world.removed() == [] and world.calls("terminal", "close") == []


def test_without_orca_the_helpers_are_still_listed_and_its_sections_are_silent(world, capsys, monkeypatch):
    _orphan_bridge(monkeypatch)
    monkeypatch.setattr("nexgen_core.cli.orca_clean_cmds._binary", lambda: None)

    assert main(["orca", "clean"]) == 0
    out = capsys.readouterr().out

    assert "Orca is not installed here" in out and "pid 41001" in out
    assert "Terminals idle" not in out and "Projects whose folder" not in out
    assert world.calls() == []


def test_the_text_reports_each_section_and_how_to_close_the_terminals(world, capsys, monkeypatch):
    _orphan_bridge(monkeypatch)
    _leftovers(world)

    assert main(["orca", "clean"]) == 0
    out = capsys.readouterr().out

    for expected in ("Orphaned helpers", "- old one, 30 h", "orca project setup-delete",
                     "nexgen orca clean --apply --terminals"):
        assert expected in out
