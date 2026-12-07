"""The browser mode of one computer: what `playwright` becomes, and `nexgen browser mode`.

A machine that never chose runs the shared manifest exactly as written; `headless` and `off` change this
machine only. Everything lives under `tmp_path`: fake home, fake state, fake Vault.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import browser_mode, i18n, mcp_state  # noqa: E402
from nexgen_core.cli import main  # noqa: E402
from nexgen_core.renderer import McpRenderer  # noqa: E402

SHIPPED = ["-y", "@playwright/mcp@0.0.86", "--extension", "--background", "--no-webmcp"]
HEADLESS = ["-y", "@playwright/mcp@0.0.86", "--no-webmcp", "--headless", "--browser", "chromium", "--isolated"]
MANIFEST = f"""schema_version: 2
servers:
  playwright:
    transport: stdio
    tier: core
    command: npx
    args: {json.dumps(SHIPPED)}
    targets: [claude]
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    folder = tmp_path / "vault" / "03-INFRA" / "agent-universal-layer" / "mcp"
    folder.mkdir(parents=True)
    (folder / "manifest.yaml").write_text(MANIFEST, encoding="utf-8")
    (tmp_path / "home").mkdir()
    for name, value in {"AGENT_VAULT_DATA": tmp_path / "vault", "KNOWLEDGE_VAULT_PATH": tmp_path / "vault",
                        "AGENT_STATE_DIR": tmp_path / "state", "NEXGEN_HOME": tmp_path / "home",
                        "HOME": tmp_path / "home", "USERPROFILE": tmp_path / "home",
                        "APPDATA": tmp_path / "home" / "roaming", "LOCALAPPDATA": tmp_path / "home" / "local",
                        "NEXGEN_DISABLE_HOST_MUTATIONS": "1"}.items():
        monkeypatch.setenv(name, str(value))
    i18n.set_language("en")
    yield tmp_path
    i18n.set_language(None)


def _rendered(env: Path) -> dict | None:
    renderer = McpRenderer(vault_data=env / "vault", home=env / "home")
    return renderer.load_resolved_servers("claude").get("playwright")


def _bot(capsys, *argv) -> tuple[int, dict]:
    code = main(["browser", "mode", *argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_a_machine_that_never_chose_runs_the_manifest_as_written(env):
    assert _rendered(env)["args"] == SHIPPED
    assert not mcp_state.mcp_state_path().exists()

    browser_mode.record("extension")

    assert _rendered(env)["args"] == SHIPPED


def test_headless_is_isolated_and_keeps_the_pin(env):
    browser_mode.record("headless")

    assert _rendered(env)["args"] == HEADLESS


def test_persistent_headless_keeps_a_profile_in_the_state_folder(env):
    browser_mode.record("headless", persistent=True)

    profile = env / "state" / "browser-profile"
    assert profile.is_dir()
    assert _rendered(env)["args"] == [*HEADLESS[:-1], "--user-data-dir", str(profile)]


def test_off_leaves_the_server_out(env):
    browser_mode.record("off")

    assert _rendered(env) is None


def test_the_command_says_previews_and_changes_with_one_object(env, capsys):
    assert _bot(capsys) == (0, {"ok": True, "changed": False, "mode": "extension", "recorded": False,
                                "persistent": False})

    code, answer = _bot(capsys, "headless", "--dry-run")
    assert (code, answer["ok"], answer["dry_run"], answer["changed"], answer["applied"]) == (0, True, True, False, False)
    assert not mcp_state.mcp_state_path().exists() and not (env / "home" / ".claude.json").exists()

    (env / "home" / ".claude.json").write_text("{}", encoding="utf-8")
    code, answer = _bot(capsys, "headless")
    assert (code, answer["changed"], answer["previous"], answer["applied"]) == (0, True, "extension", True)
    assert answer["download"] == "npx -y @playwright/mcp@0.0.86 install-browser chromium"
    written = json.loads((env / "home" / ".claude.json").read_text(encoding="utf-8"))
    assert written["mcpServers"]["playwright"]["args"][-4:] == HEADLESS[-4:]


@pytest.mark.parametrize("argv", [["off", "--persistent"], ["--persistent"]])
def test_persistent_without_headless_is_refused(env, capsys, argv):
    code, answer = _bot(capsys, *argv)

    assert code == 2 and answer["ok"] is False and answer["error"] and "headless" in answer["remedy"]
    assert not mcp_state.mcp_state_path().exists()


def test_a_manifest_without_the_extension_entry_cannot_be_turned_headless(env, capsys):
    manifest = env / "vault" / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.write_text("schema_version: 2\nservers: {}\n", encoding="utf-8")

    code, answer = _bot(capsys, "headless")

    assert code == 2 and answer["ok"] is False and answer["remedy"]
