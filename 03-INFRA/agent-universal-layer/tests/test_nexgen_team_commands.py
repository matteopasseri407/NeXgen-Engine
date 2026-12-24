"""`nexgen team plan` and `nexgen team offer`, against a pretend Orca (see fake_orca_world.py)."""
# ruff: noqa: F811
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_orca_world import _bot, _run, world  # noqa: E402,F401 - the fixture is used by name
from nexgen_core import roles  # noqa: E402 - sys.path shim for cloned checkout


def test_plan_with_no_bots_proposes_every_core_role_here_and_lists_what_is_missing(world, capsys):
    code, out = _run(capsys, "team", "plan", "--json")

    data = json.loads(out)
    assert code == 0 and data["orca"] == {"present": True, "version": "1.4.292"}
    assert [r["id"] for r in data["roles"]] == ["coordinator", "developer", "machine"]
    coordinator = data["roles"][0]
    assert coordinator["exists"] is False and coordinator["placement"] == "here"
    assert coordinator["missing"] == {"skills": ["vault-close"], "mcp": [], "spaces": ["01-NOTES", "02-PROJECTS"]}
    assert coordinator["proposal"]["purpose"].startswith("[nexgen-role:coordinator] ")


def test_plan_recognises_a_bot_by_the_marker_in_its_purpose(world, capsys):
    world.set(bots=[_bot("developer")])

    _, out = _run(capsys, "team", "plan", "--json")

    exists = {r["id"]: r["exists"] for r in json.loads(out)["roles"]}
    assert exists == {"coordinator": False, "developer": True, "machine": False}


def test_plan_proposes_adoption_for_one_unmarked_machine_bot(world, capsys, monkeypatch):
    monkeypatch.setattr("socket.gethostname", lambda: "matteo-HP-EliteBook")
    world.set(bots=[{"id": "mantyne", "name": "Mantyne",
                     "instructions": "You manage this computer with nexgen-machine-manager."}])

    _, out = _run(capsys, "orca", "plan", "--json")

    step = {s["id"]: s for s in json.loads(out)["steps"]}["machine-bot"]
    assert step["command"] == "nexgen team adopt --bot Mantyne --role machine"


def test_plan_lists_multiple_machine_candidates_and_does_not_offer_a_new_bot(world, capsys, monkeypatch):
    monkeypatch.setattr("socket.gethostname", lambda: "matteo-HP-EliteBook")
    world.set(bots=[{"id": "one", "name": "Mantyne", "purpose": "computer manager"},
                    {"id": "two", "name": "Fisso", "instructions": "machine for matteo-HP-EliteBook"}])

    _, out = _run(capsys, "orca", "plan", "--json")

    step = {s["id"]: s for s in json.loads(out)["steps"]}["machine-bot"]
    assert step["command"] == "" and "Mantyne" in step["note"] and "Fisso" in step["note"]
    assert step["who"] == "person" and "choose" in step["note"].lower()


def test_team_plan_adopts_a_clear_unmarked_developer_bot_without_offering_it(world, capsys):
    world.set(bots=[{"id": "builder", "name": "Code Keeper", "description": "Developer for repository and code work"}])

    _, out = _run(capsys, "orca", "plan", "--json")

    team = {s["id"]: s for s in json.loads(out)["steps"]}["team"]
    assert team["command"] == "nexgen team adopt --bot 'Code Keeper' --role developer"
    assert "nexgen team offer --role coordinator" in team["note"]


def test_offer_skips_a_clear_candidate_and_lists_adoption(world, capsys):
    world.set(bots=[{"id": "builder", "name": "Code Keeper", "description": "Developer for repository and code work"}])

    _, out = _run(capsys, "team", "offer", "--role", "developer", "--run", "--json")

    offer = json.loads(out)["offers"][0]
    assert offer["status"] == "adopt"
    assert offer["command"] == ["nexgen", "team", "adopt", "--bot", "Code Keeper", "--role", "developer"]
    assert world.creates() == []


def test_the_machine_marker_carries_this_computers_name(world, capsys):
    world.set(bots=[_bot("machine@other-pc")])
    _, out = _run(capsys, "team", "plan", "--json")
    assert {r["id"]: r["exists"] for r in json.loads(out)["roles"]}["machine"] is False

    world.set(bots=[_bot("machine@pc-1")])
    _, out = _run(capsys, "team", "plan", "--json")
    assert {r["id"]: r["exists"] for r in json.loads(out)["roles"]}["machine"] is True


def test_a_server_role_does_not_belong_on_a_workstation(world, capsys):
    roles.declare_role("workstation")

    _, out = _run(capsys, "team", "plan", "--json")

    placement = {r["id"]: r["placement"] for r in json.loads(out)["roles"]}
    assert placement == {"coordinator": "elsewhere", "developer": "here", "machine": "here"}


def test_a_pack_adds_its_role(world, capsys):
    _, out = _run(capsys, "team", "plan", "--pack", "mail", "--json")

    assert [r["id"] for r in json.loads(out)["roles"]] == ["coordinator", "developer", "machine", "mail"]


def test_an_unknown_pack_is_named_with_the_ones_that_exist(world, capsys):
    code, out = _run(capsys, "team", "plan", "--pack", "nope")

    assert code == 2 and "nope" in out and "mail" in out and "council" in out


def test_plan_without_orca_says_so_and_does_not_fail(world, capsys, monkeypatch, tmp_path):
    monkeypatch.delenv("ORCA_CLI_COMMAND")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))

    code, out = _run(capsys, "team", "plan")

    assert code == 0 and "Orca is not installed on this machine" in out


def test_plan_text_is_one_block_per_role(world, capsys):
    world.set(bots=[_bot("developer")])

    code, out = _run(capsys, "team", "plan")

    assert code == 0
    assert "Developer" in out and "already on Orca" in out
    assert "Coordinator" in out and "not on Orca yet" in out


def test_broken_role_files_stop_the_plan_with_a_clear_error(world, capsys, monkeypatch, tmp_path):
    team = tmp_path / "engine" / "agent-universal-layer" / "team"
    (team / "roles").mkdir(parents=True)
    (team / "team.yaml").write_text("roles: [ghost]\n", encoding="utf-8")
    monkeypatch.setenv("AGENT_ENGINE_ROOT", str(tmp_path / "engine"))

    code, out = _run(capsys, "team", "plan")

    assert code == 2 and "roles/ghost.yaml does not exist" in out


def test_offer_prints_the_exact_command_and_creates_nothing(world, capsys):
    code, out = _run(capsys, "team", "offer", "--role", "developer")

    assert code == 0 and world.creates() == []
    assert "orca bot create --offer --name Developer --purpose" in out
    assert "[nexgen-role:developer]" in out and "--does" in out and "--json" in out


def test_offer_json_lists_the_command_as_an_argument_list(world, capsys):
    _, out = _run(capsys, "team", "offer", "--role", "machine", "--json")

    (offer,) = json.loads(out)["offers"]
    assert offer["role"] == "machine" and offer["status"] == "proposed"
    assert offer["command"][:5] == ["orca", "bot", "create", "--offer", "--name"]
    assert offer["command"][5] == "Machine pc-1"
    assert "[nexgen-role:machine@pc-1]" in offer["command"][7]


def test_offer_run_hands_each_missing_role_to_orca(world, capsys):
    world.set(bots=[_bot("developer")])

    code, out = _run(capsys, "team", "offer", "--run", "--json")

    assert code == 0
    statuses = {o["role"]: o["status"] for o in json.loads(out)["offers"]}
    assert statuses == {"coordinator": "offered", "developer": "exists", "machine": "offered"}
    assert [c[c.index("--name") + 1] for c in world.creates()] == ["Coordinator", "Machine pc-1"]


def test_a_second_run_proposes_nothing_that_exists(world, capsys):
    world.set(bots=[_bot("coordinator"), _bot("developer"), _bot("machine@pc-1")])

    code, out = _run(capsys, "team", "offer", "--run")

    assert code == 0 and world.creates() == [] and "Nothing to offer" in out


def test_a_refusal_outside_a_bots_chat_is_one_clear_line(world, capsys):
    world.set(create="refuse")

    code, out = _run(capsys, "team", "offer", "--run")

    assert code == 1
    assert "It has to be run from a bot, in chat" in out
    assert len(world.creates()) == 1  # it stops at the first refusal instead of repeating it
    # What it did not send is not printed as if it had gone: the commands come under a line that says so.
    assert "orca bot create" in out and out.index("Not offered") < out.index("orca bot create")


def test_offer_leaves_a_server_role_alone_on_a_workstation_unless_asked_by_name(world, capsys):
    roles.declare_role("workstation")

    _, out = _run(capsys, "team", "offer", "--json")
    assert [o["role"] for o in json.loads(out)["offers"] if o["status"] == "proposed"] == ["developer", "machine"]

    _, out = _run(capsys, "team", "offer", "--role", "coordinator", "--json")
    assert [o["status"] for o in json.loads(out)["offers"]] == ["proposed"]


def test_offer_cannot_tell_what_exists_when_orca_does_not_answer(world, capsys):
    world.set(list_fails=True)

    code, out = _run(capsys, "team", "offer", "--run")

    assert code == 1 and world.creates() == [] and "did not answer" in out


def test_a_refusal_in_json_mode_stays_machine_readable(world, capsys):
    world.set(create="refuse")

    code, out = _run(capsys, "team", "offer", "--run", "--json")

    first = json.loads(out)["offers"][0]
    assert code == 1 and first["status"] == "refused" and "from a bot, in chat" in first["message"]

def test_plan_and_offer_include_external_pack_roles(world, capsys, tmp_path):
    extra = tmp_path / "gestionale-team"
    (extra / "roles").mkdir(parents=True)
    (extra / "team.yaml").write_text("roles:\n  - gestionale-coordinator\n", encoding="utf-8")
    (extra / "roles" / "gestionale-coordinator.yaml").write_text(
        """id: gestionale-coordinator
name: Gestionale Coordinator
purpose: Coordinates gestionale work.
lives: any
tier: standard
soul: |
  Use the gestionale skills for real instructions.
skills: [vault-save]
mcp: [vault-library]
spaces:
  read: [01-NOTES]
  write: []
pack: gestionale
""",
        encoding="utf-8",
    )
    vault = Path(world.tmp_path) / "vault"
    state = vault / "03-INFRA" / "agent-universal-layer" / "modules.state.yaml"
    state.write_text(
        "schema_version: 2\nhosts:\n  pc-1:\n    team_packs:\n      - " + str(extra).replace("\\", "/") + "\n",
        encoding="utf-8",
    )

    code, out = _run(capsys, "team", "plan", "--json")

    data = json.loads(out)
    assert code == 0
    ids = [r["id"] for r in data["roles"]]
    assert "gestionale-coordinator" in ids
    role = next(r for r in data["roles"] if r["id"] == "gestionale-coordinator")
    assert role["pack"] == "gestionale" and role["exists"] is False
    assert role["proposal"]["purpose"].startswith("[nexgen-role:gestionale-coordinator]")

    code2, out2 = _run(capsys, "team", "offer", "--role", "gestionale-coordinator", "--json")
    offer = json.loads(out2)["offers"][0]
    assert code2 == 0 and offer["role"] == "gestionale-coordinator" and offer["status"] == "proposed"
