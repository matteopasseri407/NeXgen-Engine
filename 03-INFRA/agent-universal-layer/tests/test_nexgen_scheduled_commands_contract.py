"""Every command the engine schedules or hooks is accepted by the CLI it calls.

4.0.0 wrote `ExecStart=%h/.local/bin/nexgen sync guard` into the Linux unit while the parser has `guard` as a
verb of its own: every scheduled sync exited 2 and nothing in the suite had ever handed that line to the parser.
Here each unit, each Windows wrapper and each hook command is generated into a fake home and parsed for real.
"""
from __future__ import annotations

import json
import re
import shlex
import subprocess
from pathlib import Path

import pytest
from conftest import REAL_VAULT
from nexgen_core import cli, scheduler, shims
from nexgen_core.paths import antigravity_settings, claude_settings
from nexgen_core.runtimes import dsh_hooks
from nexgen_core.runtimes.antigravity import AntigravityRuntime
from nexgen_core.runtimes.claude import ClaudeRuntime
from nexgen_core.runtimes.codex import CodexRuntime
from nexgen_core.save_reminders import ReminderSettings

HOOKS = REAL_VAULT / "03-INFRA" / "agent-universal-layer" / "hooks"
ENGINE_NAMES = (shims.PRIMARY, *shims.LEGACY_ALIASES)


def _assert_accepted(program: str, words: list[str]) -> None:
    """`program words` is a command the engine's launchers and parser both take."""
    name = program.replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".cmd")
    assert name in ENGINE_NAMES, f"{program} is not a launcher the engine writes"
    argv = [*shims.LEGACY_ALIASES.get(name, []), *words]
    try:
        args, extra = cli.build_parser().parse_known_args(argv)
    except SystemExit:
        pytest.fail(f"the CLI refuses the scheduled command: {name} {' '.join(words)}")
    assert not extra and getattr(args, "func", None), f"nothing runs for: {name} {' '.join(words)}"


def _home_with(tmp_path: Path, launcher: str) -> Path:
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    (home / ".local" / "bin" / launcher).write_text("synthetic", encoding="utf-8")
    return home


@pytest.mark.parametrize("launcher", ["nexgen", "agent-sync"])
def test_every_systemd_unit_runs_a_command_the_cli_accepts(tmp_path, monkeypatch, launcher):
    home = _home_with(tmp_path, launcher)
    monkeypatch.setattr(scheduler, "_host_mutations_disabled", lambda: False)
    monkeypatch.setattr(scheduler, "_resolve_cmd", lambda _name: None)  # no real systemctl
    scheduler.install_systemd_units(home=home, engine_root=tmp_path, vault_data=tmp_path, vault=tmp_path,
                                    log=lambda _m: None)

    lines = {
        unit.name: line.split("=", 1)[1]
        for unit in (home / ".config" / "systemd" / "user").glob("*.service")
        for line in unit.read_text(encoding="utf-8").splitlines() if line.startswith("Exec")
    }

    assert set(lines) == {"agent-sync.service", "agent-heartbeat.service", "agent-alert@.service"}
    for command in lines.values():
        program, *words = command.replace("%i", "agent-sync.service").split()
        _assert_accepted(program, words)


@pytest.mark.parametrize("launcher", ["nexgen.cmd", "agent-sync.cmd"])
def test_every_windows_wrapper_runs_a_command_the_cli_accepts(tmp_path, monkeypatch, launcher):
    home = _home_with(tmp_path, launcher)

    def fake(args, **_kwargs):  # no task exists yet, every creation succeeds
        return subprocess.CompletedProcess(args, 1 if "/Query" in args else 0, "", "")

    monkeypatch.setattr(scheduler, "_run_external", fake)
    monkeypatch.setattr(scheduler, "_host_mutations_disabled", lambda: False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    scheduler.install_scheduled_task(home=home, engine_root=tmp_path, vault_data=tmp_path, vault=tmp_path,
                                     branch="main", log=lambda _m: None)

    wrappers = sorted((home / ".local" / "state").glob("*.vbs"))

    assert [w.name for w in wrappers] == ["start-agent-heartbeat-hidden.vbs", "start-agent-sync-hidden.vbs"]
    for wrapper in wrappers:
        text = wrapper.read_text(encoding="utf-8")
        program = re.search(r'^script = "(.*)"\r?$', text, re.M).group(1)
        words = re.search(r'Chr\(34\) & " ([^"]*)", 0, True', text).group(1).split()
        _assert_accepted(program, words)


def _commands(node) -> list[str]:
    """Every `command` string anywhere in a hook file."""
    if isinstance(node, dict):
        own = [node["command"]] if isinstance(node.get("command"), str) else []
        return own + [found for value in node.values() for found in _commands(value)]
    if isinstance(node, list):
        return [found for value in node for found in _commands(value)]
    return []


def test_every_hook_command_is_a_node_script_or_one_the_cli_accepts(tmp_path, monkeypatch):
    for module in ("claude", "codex", "antigravity"):
        monkeypatch.setattr(f"nexgen_core.runtimes.{module}.shutil.which", lambda *_a, **_k: None)
    home = tmp_path / "home"
    (home / ".codex").mkdir(parents=True)
    for settings in (claude_settings(home), antigravity_settings(home)):  # each CLI has run here once
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text("{}", encoding="utf-8")
    body = tmp_path / "guardrail-catastrophic.mjs"
    body.write_text("// policy\n", encoding="utf-8")
    on = ReminderSettings(enabled=True, threshold=15)
    for runtime in (ClaudeRuntime(), CodexRuntime(), AntigravityRuntime()):
        runtime.install_guardrail(home, body, HOOKS)
        runtime.install_save_reminders(home, HOOKS, on)

    registered = [c for path in home.rglob("*.json") for c in _commands(json.loads(path.read_text(encoding="utf-8")))]
    registered += _commands(json.loads(dsh_hooks.hooks_text(tmp_path / "dsh")))

    assert len(registered) >= 8
    for command in registered:
        program, *words = shlex.split(command.replace("\\", "/"))
        if program != "node":
            _assert_accepted(program, words)


def _align_systemd(home: Path, tmp_path: Path, monkeypatch) -> list[list[str]]:
    """One alignment with a stand-in systemctl; returns the argument lists it received."""
    calls: list[list[str]] = []

    def fake(args, **_kwargs):
        calls.append(list(args[2:]))
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(scheduler, "_host_mutations_disabled", lambda: False)
    monkeypatch.setattr(scheduler, "_resolve_cmd", lambda _name: "systemctl")
    monkeypatch.setattr(scheduler, "_run_external", fake)
    scheduler.install_systemd_units(home=home, engine_root=tmp_path, vault_data=tmp_path, vault=tmp_path,
                                    log=lambda _m: None)
    return calls


def test_a_unit_with_the_4_0_0_command_is_rewritten_and_its_old_failure_forgotten(tmp_path, monkeypatch):
    """The failed state belongs to the command that is gone: left there, the doctor that follows an update would
    report a failure the update had just repaired, and roll it back."""
    home = _home_with(tmp_path, "nexgen")
    unit = home / ".config" / "systemd" / "user" / "agent-sync.service"
    unit.parent.mkdir(parents=True)
    unit.write_text("[Service]\nExecStart=%h/.local/bin/nexgen sync guard\n", encoding="utf-8")
    drop_in = unit.parent / "agent-sync.service.d" / "10-sync-verb.conf"
    drop_in.parent.mkdir()
    drop_in.write_text("[Service]\nExecStart=\nExecStart=%h/.local/bin/nexgen sync apply\n", encoding="utf-8")

    calls = _align_systemd(home, tmp_path, monkeypatch)

    assert "ExecStart=%h/.local/bin/nexgen guard\n" in unit.read_text(encoding="utf-8")
    assert calls.index(["daemon-reload"]) < calls.index(["reset-failed", "agent-sync.service"])
    assert drop_in.read_text(encoding="utf-8").endswith("nexgen sync apply\n")  # the person's file is theirs

    assert ["reset-failed", "agent-sync.service"] not in _align_systemd(home, tmp_path, monkeypatch)
