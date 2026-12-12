"""`orca.yaml` against a pretend Orca: what differs here, what `orca apply` offers and what it leaves to a person."""
# ruff: noqa: F811
from __future__ import annotations

import json
import socket
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_orca_world import _bot, _run, world  # noqa: E402,F401 - the fixture is used by name

from nexgen_core import doctor_registry, orca_align, orca_panel, orca_wanted, team_plan  # noqa: E402
from nexgen_core.checks import orca_checks  # noqa: E402
from nexgen_core.cli import engine  # noqa: E402

HOME_WITH_THREE_PCS = """\
schema_version: 1
plugins:
  acme.dusk: {}
  acme.notes: {source: acme/notes-panel, version: 1.4.0}
  acme.gpu: {computers: [pc-3]}
bots:
  Reviewer: {purpose: Reads pull requests and reports risks., agent: claude, model: sonnet, skills: [vault-save]}
  Night watch: {purpose: Checks the server every night., roles: [server], agent: codex}
  Laptop help: {purpose: Helps on the laptop., computers: [pc-2]}
"""


@pytest.fixture(autouse=True)
def patient_orca(monkeypatch):
    """The pretend Orca is a Python start per call: on a loaded runner five seconds is not always enough."""
    monkeypatch.setattr(orca_checks, "COMMAND_TIMEOUT_SECONDS", 60)


def _write(world, text: str, name: str = "orca.yaml") -> None:
    path = world.tmp_path / "vault" / "03-INFRA" / "agent-universal-layer" / "mcp" / name
    path.write_text(text, encoding="utf-8")


def _plugin(key, version="1.0.0", **more):
    return {"pluginKey": key, "version": version, "status": "idle", **more}


def _found(world, capsys, *argv):
    code, out = _run(capsys, *argv)
    return code, json.loads(out)


def _by_id(items):
    return {i["id"]: i for i in items}


def test_computer_role_filter_uses_every_registry_role(world):
    path = world.tmp_path / "vault" / "03-INFRA" / "agent-universal-layer" / "mcp" / "spaces.yaml"
    path.write_text(
        "spaces:\n  common:\n    title: Common\n    connector: vault-library\n    repo: common\n"
        "    port: 8781\n    nodes: all\nroles:\n  sales:\n    spaces: {}\n"
        "  reviewer:\n    spaces: {}\nnodes:\n  pc-1: [sales, reviewer]\n",
        encoding="utf-8")

    assert orca_wanted.computer_roles(world.tmp_path / "vault", "pc-1") == {"sales", "reviewer", "server"}


@pytest.fixture
def fleet(world, monkeypatch):
    monkeypatch.setattr(socket, "gethostname", lambda: "pc-1")
    _write(world, HOME_WITH_THREE_PCS)
    world.set(plugins=[_plugin("acme.notes", "1.3.0"), _plugin("someone.extra"),
                       _plugin("stablyai.theme", bundled=True), _plugin("local.draft", isDev=True), _plugin("local.nexgen", "0.0.1")],
              bots=[{"name": "Night watch", "agent": "claude", "specialty": "Checks."},
                    {"name": "Old bot", "agent": "claude", "specialty": "Old."},
                    {"name": "Elsewhere", "agent": "claude", "server": {"name": "vps"}},
                    _bot("developer", "Developer")])
    return world


def test_plan_says_what_is_missing_extra_and_different_on_this_computer(fleet, capsys):
    code, out = _found(fleet, capsys, "orca", "plan", "--json")

    alignment = out["alignment"]
    assert code == 0 and alignment["computer"] == "pc-1" and alignment["aligned"] is False
    assert {i["id"]: (i["state"], i["who"]) for i in alignment["differences"]} == {
        "acme.dusk": ("missing", "person"),
        "acme.notes": ("version", "person"), "someone.extra": ("extra", "person"),
        "Reviewer": ("missing", "bot"), "Night watch": ("agent", "person"), "Old bot": ("extra", "person")}
    items = _by_id(alignment["differences"])
    assert "local.nexgen" not in items  # the older engine panel is `orca_panel`'s to report, not this list's
    assert items["acme.notes"]["command"] == "orca plugin install acme/notes-panel --ref v1.4.0"
    assert items["acme.dusk"]["command"] == "orca plugin install acme.dusk"
    assert items["Reviewer"]["command"] == (
        "orca bot create --offer --name Reviewer --purpose 'Reads pull requests and reports risks.' "
        "--agent claude --does 'Model: sonnet. Skills: vault-save.' --json")
    assert "steps" in out  # the checklist the command already printed is still there


def test_alignment_lists_plugins_from_desktop_and_bots_from_service(world, monkeypatch):
    _write(world, "plugins:\n  acme.notes: {}\nbots:\n  Reviewer: {purpose: Reads pull requests.}\n")
    assert orca_wanted.load(world.tmp_path / "vault").bots is not None
    state = team_plan.OrcaState("service-cli", "1.4.299", [], "desktop-cli")
    calls = []

    def listed(binary, *args):
        calls.append((binary, args))
        return {"plugins": []} if binary == "desktop-cli" else {"bots": []}

    monkeypatch.setattr(team_plan, "read_orca", lambda: state)
    monkeypatch.setattr(orca_align, "_json", listed)

    found = orca_align.alignment(world.tmp_path / "vault")

    assert found.orca == "ok" and found.differences[0].id == "acme.notes"
    assert calls == [("desktop-cli", ("plugin", "list", "--json"))]


def test_alignment_uses_reached_orca_for_plugins_on_linux(world, monkeypatch):
    _write(world, "plugins:\n  acme.notes: {}\n")
    state = team_plan.OrcaState("service-cli", "1.4.299", [], version_source="Orca without a window")
    calls = []

    def listed(binary, *args):
        calls.append((binary, args))
        return {"plugins": []}

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(team_plan, "read_orca", lambda: state)
    monkeypatch.setattr(orca_align, "_json", listed)

    found = orca_align.alignment(world.tmp_path / "vault")

    assert found.orca == "ok" and found.differences[0].id == "acme.notes"
    assert calls == [("service-cli", ("plugin", "list", "--json"))]


def test_apply_offers_bots_and_never_installs_updates_or_enables_a_plugin(fleet, capsys):
    fleet.set(plugins=[_plugin("someone.extra")], bots=[])

    code, out = _found(fleet, capsys, "orca", "apply", "--json")

    results = _by_id(out["results"])
    assert code == 0 and out["changed"] is True
    assert {results[i]["status"] for i in ("acme.dusk", "acme.notes", "someone.extra")} == {"left"}
    assert results["acme.notes"]["command"] == "orca plugin install acme/notes-panel --ref v1.4.0"
    assert results["Reviewer"]["status"] == "offered"
    assert [c for c in fleet.calls() if c[:1] == ["plugin"] and c[1] != "list"] == []
    assert all("--offer" in c for c in fleet.creates())


def test_apply_dry_run_runs_nothing(fleet, capsys):
    code, out = _found(fleet, capsys, "orca", "apply", "--dry-run", "--json")

    assert code == 0 and out["changed"] is False
    assert {r["status"] for r in out["results"]} == {"would-run", "left"}
    assert not fleet.creates() and not [c for c in fleet.calls() if c[:2] == ["plugin", "install"]]


def test_apply_outside_a_bot_chat_prints_the_offer_instead(fleet, capsys):
    fleet.set(plugins=[], bots=[], create="refuse")

    code, out = _found(fleet, capsys, "orca", "apply", "--json")

    results = _by_id(out["results"])
    assert code == 0 and out["changed"] is False
    assert results["Reviewer"]["status"] == "refused" and results["Reviewer"]["command"].startswith("orca bot create --offer")
    assert len(fleet.creates()) == 1


def test_an_offer_orca_cannot_take_is_reported_as_a_failure(fleet, capsys):
    fleet.set(plugins=[], bots=[], create="fail")

    code, out = _found(fleet, capsys, "orca", "apply", "--json")

    results = _by_id(out["results"])
    assert code == 1 and out["ok"] is False
    assert (results["Reviewer"]["status"], results["Reviewer"]["message"]) == ("failed", "The runtime is busy.")


def test_a_disabled_or_pending_plugin_is_told_apart(world, capsys):
    _write(world, "plugins:\n  a.off: {}\n  a.waiting: {}\n  a.bad: {}\n  a.fine: {version: '1.0.0'}\n")
    world.set(plugins=[_plugin("a.off", status="disabled"), _plugin("a.waiting", status="pending"),
                       _plugin("a.bad", status="errored"), _plugin("a.fine")])

    _, out = _found(world, capsys, "orca", "plan", "--json")

    assert {i["id"]: (i["state"], i["who"]) for i in out["alignment"]["differences"]} == {
        "a.off": ("disabled", "person"), "a.waiting": ("disabled", "person"), "a.bad": ("broken", "person")}


def test_a_company_gives_plugins_by_the_roles_of_the_spaces_registry(world, capsys, monkeypatch):
    monkeypatch.setattr(socket, "gethostname", lambda: "sales-7")
    _write(world, "spaces:\n  common: {title: All, connector: vault-library, repo: common, port: 8787, nodes: all}\n"
                  "roles:\n  sales: {spaces: {read: [common]}}\n  dev: {spaces: {write: [common]}}\n"
                  "nodes: {sales-7: sales}\n", "spaces.yaml")
    _write(world, "plugins:\n  acme.crm: {roles: [sales]}\n  acme.ci: {roles: [dev]}\n")

    _, out = _found(world, capsys, "orca", "plan", "--json")

    assert out["alignment"]["roles"] == ["sales", "server"]
    assert [i["id"] for i in out["alignment"]["differences"]] == ["acme.crm"]


@pytest.mark.parametrize("text, said", [
    ("plugins:\n  a.b: {verison: '1'}\n", "unknown key 'verison'"),
    ("plugins:\n  a.b: {roles: [salse]}\n", "unknown role 'salse'"),
    ("bots:\n  X: {agent: claude}\n", "has no purpose"),
    ("bots:\n  X: {purpose: Hi., memory: keep}\n", "unknown key 'memory'"),
    ("bots:\n  X: {purpose: 'Use sk-ant-" + "a" * 30 + "'}\n", "looks like a secret"),
    ("plugins:\n  a.b: {source: 'https://user:pw@host/r.git'}\n", "looks like a secret"),
    ("bots:\n  X: {purpose: 'a & calc'}\n", "cannot be handed to Orca safely"),
    ("plugins:\n  a.b: {source: --approve}\n", "cannot be handed to Orca safely"),
    ("plugins:\n  local.nexgen: {}\n", "leave it out"),
])
def test_a_wrong_file_is_refused_with_its_line(text, said):
    with pytest.raises(orca_wanted.OrcaFileError, match=said) as caught:
        orca_wanted.parse(text, "orca.yaml", {"server"})

    assert caught.value.problems[0].line == 2


def test_a_wrong_file_stops_apply_and_reaches_sync_and_the_doctor_as_one_line(world, capsys):
    _write(world, "plugin: {}\n")

    code, out = _found(world, capsys, "orca", "apply", "--json")

    assert code == 2 and out["ok"] is False and "unknown key 'plugin'" in out["error"]
    vault = world.tmp_path / "vault"
    assert "unknown key 'plugin'" in orca_align.sync_line(vault)
    assert orca_align.check_orca_alignment(vault).severity.name == "WARN"


def test_sync_and_doctor_say_one_line_only_when_this_computer_differs(world):
    vault = world.tmp_path / "vault"
    assert orca_align.sync_line(vault) is None and orca_align.check_orca_alignment(vault) is None
    assert world.calls() == []  # without orca.yaml Orca is not even asked

    _write(world, "plugins:\n  acme.dusk: {}\n")
    assert "1 missing, 0 different, 0 extra" in orca_align.sync_line(vault)

    world.set(plugins=[_plugin("acme.dusk")])
    assert orca_align.sync_line(vault) is None
    assert orca_align.check_orca_alignment(vault).severity.name == "OK"


def test_without_orca_nothing_happens(world, capsys, monkeypatch, tmp_path):
    _write(world, HOME_WITH_THREE_PCS)
    monkeypatch.delenv("ORCA_CLI_COMMAND")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))

    code, out = _found(world, capsys, "orca", "apply", "--json")

    assert code == 0 and out["changed"] is False and out["results"] == []
    assert orca_align.sync_line(world.tmp_path / "vault") is None


def test_the_shipped_example_is_a_valid_file():
    example = Path(__file__).resolve().parents[1] / "mcp" / "orca.yaml.example"

    wanted = orca_wanted.parse(example.read_text(encoding="utf-8"), example, {"server", "workstation", "sales"})

    assert wanted.plugins and wanted.bots


def test_sync_json_carries_the_orca_line(world, capsys):
    _write(world, "plugins:\n  acme.dusk: {}\n")
    result = SimpleNamespace(exit_code=0, actions_taken=[], message="Aligned.")

    code = engine._sync_json(lambda: result)

    out = json.loads(capsys.readouterr().out)
    assert code == 0 and "1 missing" in out["orca"] and "nexgen orca apply" in out["orca"]


def test_the_doctor_runs_the_alignment_check(tmp_path):
    names: list[str] = []
    doc = SimpleNamespace(vault_data=tmp_path, home=tmp_path, state_dir=tmp_path, engine_root=tmp_path)

    doctor_registry.environment_checks(MagicMock(), lambda name, _check: names.append(name), doc)

    assert "orca.alignment" in names


def test_a_wrong_file_does_not_take_the_checklist_away_from_the_panel(world, capsys):
    _write(world, "plugin: {}\n")

    code, out = _found(world, capsys, "orca", "plan", "--json")

    assert code == 0 and out["steps"] and "unknown key 'plugin'" in out["alignment"]["error"]


def test_the_engine_panel_is_known_without_any_engine_folder_on_the_computer(world, monkeypatch, tmp_path):
    monkeypatch.setenv("AGENT_ENGINE_ROOT", str(tmp_path / "no-engine" / "03-INFRA"))
    with pytest.raises(orca_wanted.OrcaFileError, match="leave it out") as caught:
        orca_wanted.parse("plugins:\n  local.nexgen: {}\n")
    assert caught.value.problems[0].line == 2

    _write(world, "plugins: {}\n")
    world.set(plugins=[_plugin("local.nexgen", "0.0.1")])
    assert orca_align.alignment(world.tmp_path / "vault").differences == ()


def test_the_panel_id_the_rule_uses_is_the_one_the_plugin_declares():
    folder = Path(__file__).resolve().parents[3] / orca_panel.PLUGIN_DIRNAME

    assert orca_panel.shipped(folder).plugin_id == orca_panel.PANEL_ID


def test_a_bot_adopted_for_the_team_is_not_called_extra(world, capsys):
    _write(world, "schema_version: 1\nbots:\n  Reviewer: {purpose: Reads pull requests.}\n")
    world.set(bots=[{"id": "b-1", "name": "Builder", "specialty": "code"},
                    {"id": "b-2", "name": "Stray", "specialty": "other"}])
    _run(capsys, "team", "adopt", "--bot", "Builder", "--role", "developer")

    _, out = _found(world, capsys, "orca", "plan", "--json")

    differences = {(d["id"], d["state"]) for d in out["alignment"]["differences"]}
    assert differences == {("Reviewer", "missing"), ("Stray", "extra")}
    _, applied = _found(world, capsys, "orca", "apply", "--dry-run", "--json")
    assert "Builder" not in {r["id"] for r in applied["results"]}


def test_an_unreadable_adoption_record_is_one_doctor_warning(world):
    from nexgen_core import team_adopted

    _write(world, "schema_version: 1\nbots: {}\n")
    path = team_adopted.record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{", encoding="utf-8")

    outcome = orca_align.check_orca_alignment(world.tmp_path / "vault")

    assert outcome.severity.name == "WARN" and "team-adopted.json" in outcome.message
