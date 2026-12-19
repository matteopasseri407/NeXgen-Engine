"""Tests for the public base guardrail policy install path."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.guard import GuardRunner
from nexgen_core.runtimes.claude import ClaudeRuntime

REAL_HOOKS = Path(__file__).resolve().parents[1] / "hooks"


def _real_hooks(tmp_path: Path) -> Path:
    target = tmp_path / "engine-hooks"
    shutil.copytree(REAL_HOOKS, target)
    return target


@pytest.fixture(autouse=True)
def _no_ambient_binaries(monkeypatch):
    for mod in ("claude", "codex", "opencode", "antigravity"):
        monkeypatch.setattr(f"nexgen_core.runtimes.{mod}.shutil.which", lambda name: None)


def _make_runner(tmp_path: Path, *, with_private_body: bool = False) -> GuardRunner:
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    vault = tmp_path / "vault"
    engine_root = tmp_path / "engine" / "03-INFRA"
    hooks_dir = engine_root / "agent-universal-layer" / "hooks"
    hooks_dir.mkdir(parents=True)
    # copy real hook files so base body/policy exists
    for name in ("nexgen-guardrail-core.mjs", "claude-guardrail-adapter.mjs", "codex-guardrail-adapter.mjs",
                 "opencode-guardrail-plugin.mjs", "antigravity-guardrail-adapter.mjs",
                 "nexgen-guardrail-base.mjs", "nexgen-guardrail-base-policy.json"):
        src = REAL_HOOKS / name
        if src.is_file():
            shutil.copy2(src, hooks_dir / name)
    if with_private_body:
        perm = vault / "03-INFRA" / "agent-universal-layer" / "permissions"
        perm.mkdir(parents=True)
        body = perm / "private-body.mjs"
        body.write_text("// private policy\n", encoding="utf-8")
        (perm / "manifest.yaml").write_text("hooks:\n  - file: private-body.mjs\n    name: private\n", encoding="utf-8")
    return GuardRunner(vault_data=vault, engine_root=engine_root, home=home)


def test_no_private_policy_installs_public_base_body(tmp_path: Path):
    runner = _make_runner(tmp_path, with_private_body=False)
    # simulate claude installed
    (runner.home / ".claude").mkdir(parents=True)
    (runner.home / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    actions = runner.apply_runtime_permissions()
    assert any("claude" in a.lower() for a in actions)
    settings = json.loads((runner.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
    pretool = settings["hooks"]["PreToolUse"]
    # base policy needs MCP matcher
    assert pretool[0]["matcher"] == "Bash|PowerShell|mcp__.*"
    body_dst = runner.home / ".claude" / "nexgen-guardrail-hooks" / "nexgen-guardrail-base.mjs"
    policy_dst = runner.home / ".claude" / "nexgen-guardrail-hooks" / "nexgen-guardrail-base-policy.json"
    assert body_dst.is_file()
    assert policy_dst.is_file()
    sidecar = json.loads((runner.home / ".claude" / "nexgen-guardrail.config.json").read_text(encoding="utf-8"))
    assert sidecar["hooks"][0]["file"].endswith("nexgen-guardrail-base.mjs")


def test_private_policy_keeps_existing_behavior_and_matcher(tmp_path: Path):
    runner = _make_runner(tmp_path, with_private_body=True)
    (runner.home / ".claude").mkdir(parents=True)
    (runner.home / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    actions = runner.apply_runtime_permissions()
    assert any("claude" in a.lower() for a in actions)
    settings = json.loads((runner.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
    pretool = settings["hooks"]["PreToolUse"]
    # private policy keeps narrow matcher (no behavior change)
    assert pretool[0]["matcher"] == "Bash|PowerShell"
    body_dst = runner.home / ".claude" / "nexgen-guardrail-hooks" / "private-body.mjs"
    assert body_dst.is_file()


def test_private_overlay_widens_and_restricts(tmp_path: Path):
    runner = _make_runner(tmp_path, with_private_body=False)
    perm = runner.vault_data / "03-INFRA" / "agent-universal-layer" / "permissions"
    perm.mkdir(parents=True)
    overlay = {
        "version": 1,
        "default_level": "trace",
        "rules": [
            {"id": "overlay.allow.push", "level": "free", "tool": "shell",
             "match": {"command_regex": "git\\s+push\\b.*\\bmain\\b"}}
        ],
    }
    (perm / "overlay.json").write_text(json.dumps(overlay), encoding="utf-8")
    (perm / "manifest.yaml").write_text("policy_overlay: overlay.json\n", encoding="utf-8")
    (runner.home / ".claude").mkdir(parents=True)
    (runner.home / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
    runner.apply_runtime_permissions()
    overlay_dst = runner.home / ".claude" / "nexgen-guardrail-hooks" / "nexgen-guardrail-base-overlay.json"
    assert overlay_dst.is_file()
    # the overlay makes git push main allowed
    proc = __import__("subprocess").run(
        ["node", str(runner.home / ".claude" / "nexgen-guardrail-hooks" / "nexgen-guardrail-base.mjs")],
        input=json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git push origin main"}}),
        text=True, capture_output=True, timeout=10, check=False,
    )
    assert proc.stdout.strip() == ""
