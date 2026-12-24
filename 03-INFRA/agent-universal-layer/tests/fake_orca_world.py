"""A pretend Orca for the tests of the commands that talk to it.

`ORCA_CLI_COMMAND` points at a small script that answers the way the real help
describes (a list of bots, a refusal outside a bot's chat, a plugin list) and
records every call. No test calls the real Orca.
"""
from __future__ import annotations

import json
import socket
import stat
import sys
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ENGINE / "scripts"))

from nexgen_core import i18n, roles  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import main  # noqa: E402 - sys.path shim for cloned checkout

FAKE = '''\
import json, os, sys
scenario = json.load(open(os.environ["FAKE_ORCA_SCENARIO"]))
args = sys.argv[1:]
with open(scenario["log"], "a") as log:
    log.write(json.dumps(args) + "\\n")
def ok(result):
    print(json.dumps({"ok": True, "result": result}))
if args == ["--version"]:
    print(os.environ.get("FAKE_ORCA_VERSION", scenario.get("version", "1.4.292")))
elif args[:2] == ["bot", "list"]:
    if scenario.get("list_fails"):
        sys.exit(1)
    ok({"bots": scenario.get("bots", [])})
elif args[:2] == ["bot", "create"]:
    if scenario.get("create") == "refuse":
        print(json.dumps({"ok": False, "error": {"code": "invalid_argument", "message": "Run this from a bot's chat."}}))
        sys.exit(1)
    if scenario.get("create") == "fail":
        print(json.dumps({"ok": False, "error": {"code": "runtime_error", "message": "The runtime is busy."}}))
        sys.exit(1)
    ok({"offered": True})
elif args[:2] == ["agent", "models"]:
    ok({"models": [{"id": i} for i in scenario.get("models", [])]})
elif args[:2] == ["automations", "list"]:
    ok({"automations": scenario.get("automations", [])})
elif args[:2] == ["account", "list"]:
    if "limits" not in scenario:
        sys.exit(1)
    ok({"claude": {"accounts": []}, "rateLimits": scenario["limits"]})
elif args[:2] == ["plugin", "list"]:
    if scenario.get("plugins_fail"):
        sys.exit(1)
    ok({"plugins": scenario.get("plugins", [])})
elif args[:3] == ["workspace", "cleanup", "rules"]:
    off = scenario.get("cleanup_off", [])
    ok({key: {"enabled": key not in off} for key in (
        "botWorkspaces", "merged", "unchanged", "inactive", "automationRuns", "orchestrationWorkers")})
else:
    sys.exit(2)
'''


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A scratch home and vault, the shipped engine, and a pretend Orca whose answers a test sets."""
    for name in ("XDG_STATE_HOME", "AGENT_STATE_DIR", "NEXGEN_HOME", "ORCA_CLI_COMMAND"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    vault = tmp_path / "vault"
    layer = vault / "03-INFRA" / "agent-universal-layer"
    (layer / "skills").mkdir(parents=True)
    (layer / "mcp").mkdir(parents=True)
    (layer / "skills" / "skills.manifest.yaml").write_text(
        "skills:\n  vault-save:\n    origin: vault\n", encoding="utf-8")
    (layer / "mcp" / "manifest.yaml").write_text(
        "schema_version: 1\nservers:\n  vault-library:\n    transport: stdio\n    command: fake-cmd\n"
        "    targets: [claude]\n", encoding="utf-8")
    (vault / "04-NOW").mkdir()
    monkeypatch.setenv("AGENT_VAULT_DATA", str(vault))
    monkeypatch.setenv("AGENT_ENGINE_ROOT", str(ENGINE))
    monkeypatch.setattr(socket, "gethostname", lambda: "pc-1")
    i18n.set_language("en")
    roles.declare_role("server")

    script = tmp_path / "fake_orca.py"
    script.write_text(FAKE, encoding="utf-8")
    if sys.platform == "win32":
        launcher = tmp_path / "orca.cmd"
        launcher.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        launcher = tmp_path / "orca"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        launcher.chmod(launcher.stat().st_mode | stat.S_IEXEC)
    scenario = tmp_path / "scenario.json"
    log = tmp_path / "calls.log"
    monkeypatch.setenv("FAKE_ORCA_SCENARIO", str(scenario))
    monkeypatch.setenv("ORCA_CLI_COMMAND", str(launcher))

    class World:
        def set(self, **answers):
            scenario.write_text(json.dumps({"log": str(log), **answers}), encoding="utf-8")

        def calls(self):
            return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

        def creates(self):
            return [c for c in self.calls() if c[:2] == ["bot", "create"]]

    w = World()
    w.set()
    w.tmp_path = tmp_path
    return w


def _run(capsys, *argv):
    code = main(list(argv))
    return code, capsys.readouterr().out


def _bot(role_id, name="x"):
    return {"id": "b-" + role_id, "name": name, "specialty": f"[nexgen-role:{role_id}] one line…"}
