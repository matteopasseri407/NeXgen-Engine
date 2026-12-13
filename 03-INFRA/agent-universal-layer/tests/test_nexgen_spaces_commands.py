"""`nexgen space` and `nexgen role assign`: line-by-line edits, one JSON object, and what stays for a keyboard."""
from __future__ import annotations

import json

import pytest
from spaces_fixtures import EXAMPLE, company

from nexgen_core import apply_change, roles
from nexgen_core.cli import main
from nexgen_core.spaces import parse

REGISTRY = EXAMPLE.read_text(encoding="utf-8")


@pytest.fixture
def aligned(monkeypatch):
    """Record the alignments instead of writing the CLI files."""
    calls: list[str] = []
    monkeypatch.setattr(apply_change, "align_mcp", lambda cli: calls.append("mcp") or {"applied": True, "needs_sync": False})
    monkeypatch.setattr(apply_change, "align_skills", lambda: calls.append("skills") or {"applied": True, "needs_sync": False})
    return calls


def _run(capsys, *argv) -> tuple[int, dict]:
    code = main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_grant_changes_one_line_keeps_the_comments_and_says_what_a_person_does(tmp_path, monkeypatch, capsys, aligned):
    mcp = company(tmp_path, monkeypatch, registry=REGISTRY)
    path = mcp / "spaces.yaml"

    code, answer = _run(capsys, "space", "grant", "administration", "office-3")

    assert code == 0 and answer["ok"] and answer["changed"] and answer["applied"] and aligned == ["mcp"]
    after = path.read_text(encoding="utf-8")
    changed = [(a, b) for a, b in zip(REGISTRY.splitlines(), after.splitlines()) if a != b]
    assert changed == [("    nodes: [office-1, server]  # only these computers write",
                        "    nodes: [office-1, server, office-3]  # only these computers write")]
    commands = [step["command"] for step in answer["next_steps"] if step["command"]]
    assert "nexgen secret set VAULT_ADMINISTRATION_TOKEN --this-host" in commands
    assert "nexgen secret set VAULT_ADMINISTRATION_URL --this-host" in commands
    assert "python -m vault_mcp_server.admin add --space administration --id office-3" in commands
    assert commands[0] == "nexgen vault push"  # the server must have the registry before it hands out a token


def test_a_dry_run_writes_nothing_and_a_repeat_changes_nothing(tmp_path, monkeypatch, capsys, aligned):
    mcp = company(tmp_path, monkeypatch, registry=REGISTRY)

    code, answer = _run(capsys, "space", "grant", "client-nda", "office-1", "--read-only", "--dry-run")
    assert code == 0 and answer["dry_run"] and answer["changed"] and not answer["applied"]
    code, answer = _run(capsys, "space", "grant", "administration", "office-1")

    assert code == 0 and not answer["changed"] and answer["next_steps"] == []
    assert (mcp / "spaces.yaml").read_text(encoding="utf-8") == REGISTRY and aligned == []


def test_read_only_moves_the_computer_and_revoke_takes_the_space_away(tmp_path, monkeypatch, capsys, aligned):
    mcp = company(tmp_path, monkeypatch, registry=REGISTRY)

    assert _run(capsys, "space", "grant", "administration", "office-1", "--read-only")[0] == 0
    assert parse((mcp / "spaces.yaml").read_text(encoding="utf-8")).access("office-1")["administration"] == "read"
    code, answer = _run(capsys, "space", "revoke", "administration", "office-1")

    assert code == 0 and "administration" not in parse((mcp / "spaces.yaml").read_text(encoding="utf-8")).access("office-1")
    commands = [step["command"] for step in answer["next_steps"]]
    assert "nexgen secret remove VAULT_ADMINISTRATION_TOKEN" in commands
    assert "python -m vault_mcp_server.admin revoke --space administration --id office-1" in commands


@pytest.mark.parametrize("argv", [
    ("space", "revoke", "common", "office-1"),  # given to every computer
    ("space", "revoke", "client-nda", "design-1"),  # comes from its role
    ("space", "remove", "client-nda"),  # a role lists it
    ("space", "remove", "common"),
    ("space", "grant", "payroll", "office-1"),
    ("role", "assign", "office-1", "boss"),
])
def test_a_refused_change_says_why_and_what_to_do_and_writes_nothing(tmp_path, monkeypatch, capsys, aligned, argv):
    mcp = company(tmp_path, monkeypatch, registry=REGISTRY)

    code, answer = _run(capsys, *argv)

    assert code != 0 and answer["ok"] is False and answer["error"] and answer["remedy"]
    assert (mcp / "spaces.yaml").read_text(encoding="utf-8") == REGISTRY and aligned == []


def test_the_first_space_also_declares_the_company_one_and_add_remove_round_trip(tmp_path, monkeypatch, capsys, aligned):
    mcp = company(tmp_path, monkeypatch)

    assert _run(capsys, "space", "add", "personnel", "--title", "Personnel: contracts", "--node", "office-1",
                "--dry-run")[0] == 0
    assert not (mcp / "spaces.yaml").exists()
    code, answer = _run(capsys, "space", "add", "personnel", "--title", "Personnel: contracts", "--node", "office-1")
    registry = parse((mcp / "spaces.yaml").read_text(encoding="utf-8"))

    assert code == 0 and set(registry.spaces) == {"common", "personnel"}
    assert registry.spaces["personnel"].port == 8788 and registry.spaces["personnel"].title == "Personnel: contracts"
    assert any("8788" in step["what"] for step in answer["next_steps"])
    assert _run(capsys, "space", "remove", "personnel")[0] == 0
    assert set(parse((mcp / "spaces.yaml").read_text(encoding="utf-8")).spaces) == {"common"}


def test_a_role_is_assigned_and_taken_away_and_the_views_follow(tmp_path, monkeypatch, capsys, aligned):
    mcp = company(tmp_path, monkeypatch, registry=REGISTRY)
    path = mcp / "spaces.yaml"

    code, answer = _run(capsys, "role", "assign", "office-2", "project-lead")
    assert code == 0 and answer["role"] == "project-lead" and aligned == ["mcp", "skills"]
    assert parse(path.read_text(encoding="utf-8")).role_of("office-2").name == "project-lead"
    assert _run(capsys, "role", "unassign", "office-2")[0] == 0

    assert path.read_text(encoding="utf-8") == REGISTRY


def test_assigning_and_removing_one_role_keeps_the_other_role_grants(tmp_path, monkeypatch, capsys, aligned):
    text = REGISTRY.replace("roles:\n", "roles:\n  auditor:\n    spaces:\n      write: [administration]\n    mcp: [vault-library]\n    skills: [audit-skill]\n")
    mcp = company(tmp_path, monkeypatch, registry=text, computer="design-1")
    path = mcp / "spaces.yaml"

    assert _run(capsys, "role", "assign", "design-1", "auditor")[0] == 0
    registry = parse(path.read_text(encoding="utf-8"))
    assert {role.name for role in registry.roles_of("design-1")} == {"project-lead", "auditor"}
    assert registry.access("design-1")["administration"] == "write"
    _, listed = _run(capsys, "space", "list")
    assert {row["space"]: row["access_here"] for row in listed["spaces"]}["administration"] == "write"
    assert _run(capsys, "role", "unassign", "design-1", "auditor")[0] == 0

    registry = parse(path.read_text(encoding="utf-8"))
    assert [role.name for role in registry.roles_of("design-1")] == ["project-lead"]
    assert registry.access("design-1")["administration"] == "read"
    assert registry.access("design-1")["client-nda"] == "write"


def test_a_computer_written_with_its_domain_keeps_one_line(tmp_path, monkeypatch, capsys, aligned):
    mcp = company(tmp_path, monkeypatch, registry=REGISTRY)

    assert _run(capsys, "role", "unassign", "design-1.local")[0] == 0

    assert parse((mcp / "spaces.yaml").read_text(encoding="utf-8")).assigned == {}


def test_list_and_show_answer_for_this_computer_and_the_text_form_works(tmp_path, monkeypatch, capsys):
    company(tmp_path, monkeypatch, registry=REGISTRY.replace("\n", "\r\n"), computer="office-2")

    code, listed = _run(capsys, "space", "list")
    assert code == 0 and {r["space"]: r["access_here"] for r in listed["spaces"]} == {
        "common": "write", "administration": "read", "client-nda": None}
    code, shown = _run(capsys, "space", "show", "client-nda")
    assert shown["computers"] == [{"computer": "design-1", "access": "write", "from": "role"}]
    assert shown["token_variable"] == "VAULT_CLIENT_NDA_TOKEN"
    assert main(["role"]) == 0 and "no role" in capsys.readouterr().out


def test_an_edit_keeps_windows_line_endings(tmp_path, monkeypatch, capsys, aligned):
    mcp = company(tmp_path, monkeypatch, registry=REGISTRY.replace("\n", "\r\n"))

    assert _run(capsys, "role", "assign", "office-2", "project-lead")[0] == 0

    raw = (mcp / "spaces.yaml").read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n")


@pytest.mark.parametrize("argv", [
    ("space", "grant", "administration", "office-3"),
    ("role", "assign", "office-3", "project-lead"),
])
def test_on_the_server_the_publish_step_points_to_a_computer_that_publishes(tmp_path, monkeypatch, capsys, aligned, argv):
    company(tmp_path, monkeypatch, registry=REGISTRY)
    monkeypatch.delenv("AGENT_STATE_DIR", raising=False)
    assert roles.declare_role(roles.SERVER_ROLE)

    code, answer = _run(capsys, *argv)

    publish = [step for step in answer["next_steps"] if step["command"] == "nexgen vault push"]
    assert code == 0 and [step["where"] for step in publish] == ["another computer"]
    assert "run the same command on a computer that publishes the Vault" in publish[0]["what"]

