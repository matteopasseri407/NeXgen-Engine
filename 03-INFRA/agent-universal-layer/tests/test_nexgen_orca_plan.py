"""`nexgen orca plan`, against a pretend Orca (see fake_orca_world.py)."""
# ruff: noqa: F811
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_orca_world import _bot, _run, world  # noqa: E402,F401 - the fixture is used by name
from nexgen_core import i18n, team_plan  # noqa: E402
from nexgen_core.cli import orca_clean_cmds  # noqa: E402

_DESKTOP_BINARY = team_plan._desktop_binary


def _steps(out):
    return {s["id"]: s for s in json.loads(out)["steps"]}


def test_orca_plan_on_a_fresh_orca_lists_what_is_left(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")

    code, out = _run(capsys, "orca", "plan", "--json")

    steps = _steps(out)
    assert code == 0
    assert steps["orca"]["status"] == "done" and "1.4.292" in steps["orca"]["note"]
    assert steps["server-secrets"]["status"] == "not-applicable"
    assert steps["panel"]["status"] == "todo" and steps["panel"]["who"] == "person"
    folder = (Path(__file__).resolve().parents[3] / "orca-plugin").as_posix()
    assert steps["panel"]["command"] == f"orca plugin install {folder}"
    assert steps["team"] == {**steps["team"], "status": "todo", "who": "bot", "command": "nexgen team offer --run"}
    assert steps["machine-bot"]["command"] == "nexgen team offer --role machine --run"
    for step_id in ("team", "machine-bot"):
        assert steps[step_id]["note"].startswith("New card: run it from a bot's chat, the person presses Create.")
    assert steps["automation:machine:weekly-health-check"]["command"].startswith("orca automations create --name ")
    assert steps["automation:machine:weekly-health-check"]["who"] == "bot"


def test_missing_orca_yaml_is_explained_in_plan(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")

    _, out = _run(capsys, "orca", "plan", "--json")

    assert "alignment" in json.loads(out)
    assert "no orca.yaml" in json.loads(out)["alignment"]["message"].lower()
    assert "orca.yaml.example" in json.loads(out)["alignment"]["message"]


def test_missing_orca_yaml_plan_message_is_italian_when_requested(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    i18n.set_language("it")

    _, out = _run(capsys, "orca", "plan", "--json")

    message = json.loads(out)["alignment"]["message"]
    assert message.startswith("Nel Vault manca orca.yaml") and "not compared" not in message


def test_windowed_app_is_probed_without_display_and_owns_panel_and_version(world, capsys, monkeypatch):
    _linux_without_screen(monkeypatch)
    monkeypatch.setattr(team_plan, "_desktop_binary", _DESKTOP_BINARY)
    app_dir = world.tmp_path / "app-bin"
    app_dir.mkdir()
    app = app_dir / ("orca-ide.cmd" if os.name == "nt" else "orca-ide")
    app.write_text(f'@echo off\r\nset FAKE_ORCA_VERSION=1.4.306\r\n"{sys.executable}" "{world.tmp_path / "fake_orca.py"}" %*\r\n'
                   if os.name == "nt" else
                   f'#!/bin/sh\nFAKE_ORCA_VERSION=1.4.306 exec "{sys.executable}" "{world.tmp_path / "fake_orca.py"}" "$@"\n', encoding="utf-8")
    if os.name != "nt":
        app.chmod(0o755)
    monkeypatch.setattr(team_plan, "_desktop_binary", _DESKTOP_BINARY)
    monkeypatch.setattr(team_plan.shutil, "which", lambda name: str(app) if name == "orca-ide" else None)
    monkeypatch.setenv("PATH", str(app_dir) + os.pathsep + os.environ.get("PATH", ""))
    world.set(version="1.4.299", plugins=[{"pluginKey": "local.nexgen"}], bots=[], automations=[])

    _, out = _run(capsys, "orca", "plan", "--json")

    payload = json.loads(out)
    assert payload["orca"]["version"] == "1.4.306"
    assert _steps(out)["panel"]["status"] == "done"


def test_orca_plan_marks_done_what_orca_already_has(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    world.set(bots=[_bot("coordinator"), _bot("developer"), _bot("machine@pc-1")],
              plugins=[{"pluginKey": "local.nexgen", "name": "NeXgen"}],
              automations=[{"name": "Machine pc-1: Weekly health check"}])

    _, out = _run(capsys, "orca", "plan", "--json")

    assert {k: v["status"] for k, v in _steps(out).items()} == {
        "orca": "done", "server-secrets": "not-applicable", "panel": "done", "team": "todo",
        "machine-bot": "todo", "automation:machine:weekly-health-check": "done",
        "automation:machine:daily-end-of-work-cleanup": "todo"}
    assert _steps(out)["machine-bot"]["command"] == "nexgen team adopt --bot x --role machine"


def test_existing_machine_bot_with_declared_role_is_adopted_not_created(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    world.set(bots=[{"id": "mantyne", "name": "Mantyne", "role": "machine"}])

    _, out = _run(capsys, "orca", "plan", "--json")

    step = _steps(out)["machine-bot"]
    assert step["status"] == "todo"
    assert step["command"] == "nexgen team adopt --bot Mantyne --role machine"


def test_existing_machine_bot_with_its_declared_purpose_is_adopted(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    world.set(bots=[{"id": "mantyne", "name": "Mantyne",
                     "specialty": "One per computer: governs NeXgen on this machine from the phone, with a yes before every change."}])

    _, out = _run(capsys, "orca", "plan", "--json")

    step = _steps(out)["machine-bot"]
    assert step["command"] == "nexgen team adopt --bot Mantyne --role machine"


def test_equivalent_automation_is_not_repeated_for_the_existing_bot(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("socket.gethostname", lambda: "pc-1")
    world.set(bots=[{"id": "mantyne", "name": "Mantyne", "role": "machine"}], automations=[
        {"name": "Health", "bot": "Mantyne", "trigger": "0 9 * * 1", "prompt": "Run nexgen doctor --json"},
        {"name": "Cleanup", "bot": "Mantyne", "trigger": "30 4 * * *", "prompt": "Run nexgen orca clean --apply"},
    ])

    _, out = _run(capsys, "orca", "plan", "--json")

    steps = _steps(out)
    assert steps["automation:machine:weekly-health-check"]["status"] == "done"
    assert steps["automation:machine:daily-end-of-work-cleanup"]["status"] == "done"


def test_clean_precheck_uses_zero_for_work_and_one_for_nothing(monkeypatch, capsys):
    args = SimpleNamespace(into=None, terminals=False, json=False)
    clean = SimpleNamespace(workspaces=[], helpers=[], terminals=[], projects=[], orca=True, silent=None)
    monkeypatch.setattr(orca_clean_cmds, "collect", lambda *a, **k: clean)
    assert orca_clean_cmds._check("orca", args) == 1
    found = SimpleNamespace(verdict="removable")
    dirty = SimpleNamespace(workspaces=[found], helpers=[], terminals=[], projects=[], orca=True, silent=None)
    monkeypatch.setattr(orca_clean_cmds, "collect", lambda *a, **k: dirty)
    assert orca_clean_cmds._check("orca", args) == 0


def test_the_daily_cleanup_runs_behind_its_check_on_the_agents_cheapest_model(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("socket.gethostname", lambda: "pc-1")
    world.set(bots=[{**_bot("machine@pc-1"), "name": "Machine pc-1", "agent": "claude"}],
              models=["claude-opus-9", "claude-haiku-9", "claude-haiku-8"])

    _, out = _run(capsys, "orca", "plan", "--json")
    command = _steps(out)["automation:machine:daily-end-of-work-cleanup"]["command"]

    assert "--precheck 'nexgen orca clean --check' --precheck-timeout 300" in command
    assert command.endswith("--model claude-haiku-9")
    assert "nexgen orca clean --apply" in command and "'0 8 * * *'" in command
    health = _steps(out)["automation:machine:weekly-health-check"]["command"]
    assert "--precheck 'nexgen doctor --check'" in health and health.endswith("--model claude-haiku-9")


def test_an_agent_with_no_cheaper_family_keeps_the_bots_model_and_says_so(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("socket.gethostname", lambda: "pc-1")
    world.set(bots=[{**_bot("machine@pc-1"), "name": "Machine pc-1", "agent": "antigravity"}], models=["some-model"])

    _, out = _run(capsys, "orca", "plan", "--json")
    step = _steps(out)["automation:machine:daily-end-of-work-cleanup"]

    assert "--model" not in step["command"] and "No cheaper model" in step["note"]


def _linux_without_screen(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)


def test_orca_plan_on_linux_without_a_server_unit_has_nothing_to_do_for_the_secrets(world, capsys, monkeypatch):
    _linux_without_screen(monkeypatch)
    monkeypatch.setattr(team_plan, "_desktop_binary", lambda: None)

    _, out = _run(capsys, "orca", "plan", "--json")

    steps = _steps(out)
    assert steps["server-secrets"]["status"] == "done" and steps["server-secrets"]["command"] == "nexgen doctor --fix"
    assert steps["panel"]["status"] == "not-applicable"  # no screen here


def test_orca_plan_on_linux_asks_for_the_fix_when_the_server_unit_misses_the_deposit(world, capsys, monkeypatch):
    _linux_without_screen(monkeypatch)
    config = world.tmp_path / ".config"
    (config / "systemd" / "user").mkdir(parents=True)
    (config / "systemd" / "user" / "orca-server.service").write_text(
        "[Service]\nExecStart=/usr/bin/orca serve\n", encoding="utf-8")
    (config / "nexgen").mkdir()
    (config / "nexgen" / "secrets.env").write_text("export VAULT_LIBRARY_TOKEN=x\n", encoding="utf-8")
    manifest = world.tmp_path / "vault" / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.write_text(
        "schema_version: 1\nservers:\n  vault-library:\n    transport: http\n    url: http://h/mcp\n"
        "    auth:\n      env: VAULT_LIBRARY_TOKEN\n    targets: [claude]\n", encoding="utf-8")

    _, out = _run(capsys, "orca", "plan", "--json")

    step = _steps(out)["server-secrets"]
    assert step["status"] == "todo" and step["command"] == "nexgen doctor --fix" and "secrets deposit" in step["note"]


def test_orca_plan_recognises_the_panel_by_the_id_in_its_manifest(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    world.set(plugins=[{"pluginKey": "local.nexgen-lookalike"}, {"pluginKey": "other.panel"}])

    _, out = _run(capsys, "orca", "plan", "--json")

    assert _steps(out)["panel"]["status"] == "todo"  # a name that merely contains "nexgen" is not the panel


def test_orca_plan_has_no_panel_step_to_run_when_the_install_carries_no_plugin_folder(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("nexgen_core.orca_panel.PLUGIN_DIRNAME", "no-such-folder")

    _, out = _run(capsys, "orca", "plan", "--json")

    assert _steps(out)["panel"]["status"] == "not-applicable"


def test_orca_plan_without_orca_says_so_and_does_not_fail(world, capsys, monkeypatch, tmp_path):
    monkeypatch.delenv("ORCA_CLI_COMMAND")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))

    code, out = _run(capsys, "orca", "plan", "--json")

    steps = _steps(out)
    assert code == 0 and steps["orca"]["status"] == "todo" and steps["orca"]["who"] == "person"
    assert steps["team"]["status"] == "todo"


def test_orca_plan_has_no_local_models_step_when_no_file_is_declared(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")

    _, out = _run(capsys, "orca", "plan", "--json")

    assert "local-models" not in _steps(out)


def test_orca_plan_adds_the_local_models_step_when_the_file_exists(world, capsys, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    declared = world.tmp_path / "local-models.yaml"
    monkeypatch.setenv("NEXGEN_LOCAL_MODELS", str(declared))
    declared.write_text("models: [", encoding="utf-8")  # a file that does not parse

    code, out = _run(capsys, "orca", "plan", "--json")

    step = _steps(out)["local-models"]
    assert code == 0
    assert (step["status"], step["who"], step["command"]) == ("todo", "person", "nexgen local status --json")
    assert step["note"]
    assert list(_steps(out))[:4] == ["orca", "server-secrets", "panel", "local-models"]  # the existing steps keep their order


def test_orca_plan_marks_the_local_models_step_done_when_the_declaration_is_usable(world, capsys, monkeypatch):
    # The platform stays real: shutil.which reads sys.platform, and a pretend win32 on Linux wants a PATHEXT suffix.
    declared = world.tmp_path / "local-models.yaml"
    monkeypatch.setenv("NEXGEN_LOCAL_MODELS", str(declared))
    declared.write_text(
        "models:\n  - name: tiny\n"
        f"    start: [{json.dumps(sys.executable)}, \"-m\", \"http.server\", \"8099\"]\n"
        "    health: http://127.0.0.1:8099/\n    opencode_model: local/tiny\n", encoding="utf-8")

    _, out = _run(capsys, "orca", "plan", "--json")

    step = _steps(out)["local-models"]
    assert (step["status"], step["note"]) == ("done", "")
