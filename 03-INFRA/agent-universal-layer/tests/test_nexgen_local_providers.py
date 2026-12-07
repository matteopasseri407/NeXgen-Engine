"""The declared models in the CLIs' files: a local provider, never the default, and nothing for who declares none."""
from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core.mcp_render import local_providers, opencode  # noqa: E402
from nexgen_core.renderer import McpRenderer  # noqa: E402

OPENCODE = '{\n  // mine\n  "model": "anthropic/claude",\n  "providers": {"mine": {"name": "kept"}}\n}\n'
CODEX = ('model = "gpt-main"\nmodel_provider = "openai"\n\n[model_providers.mine]\nname = "kept"\n'
         'base_url = "https://example.invalid/v1"\n')
MODELS = """models:
  - {name: tiny, engine: llama.cpp, model: /m/tiny.gguf, port: 8081, ctx: 32768}
  - {name: big, engine: strata, profile: app-1, model: qwen-big, port: 8080, api_key_env: STRATA_KEY}
  - {name: open, engine: unsloth, model: "Org/Model-GGUF:Q4_K_M"}
  - {name: own, start: [x], health: "http://127.0.0.1:8099/h", opencode_model: local/own}
"""


class Machine:
    def __init__(self, root: Path):
        self.home, vault = root / "home", root / "vault"
        manifest = vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
        manifest.parent.mkdir(parents=True)
        manifest.write_text("schema_version: 1\nservers: {}\n", encoding="utf-8")
        self.opencode = self.home / ".config" / "opencode" / "opencode.jsonc"
        self.codex = self.home / ".codex" / "config.toml"
        for path, text in ((self.opencode, OPENCODE), (self.codex, CODEX)):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.models = self.home / ".config" / "nexgen" / "local-models.yaml"
        self.renderer = McpRenderer(vault_data=vault, engine_root=SCRIPTS_DIR.parent, home=self.home)

    def declare(self, text: str) -> None:
        self.models.parent.mkdir(parents=True, exist_ok=True)
        self.models.write_text(text, encoding="utf-8")

    def render(self) -> tuple[dict, dict]:
        self.renderer.render_opencode(write=True)
        self.renderer.render_codex(write=True)
        from nexgen_core.jsonc import parse_jsonc

        return (parse_jsonc(self.opencode.read_text(encoding="utf-8")),
                tomllib.loads(self.codex.read_text(encoding="utf-8")))


@pytest.fixture
def machine(tmp_path, monkeypatch):
    monkeypatch.delenv("NEXGEN_LOCAL_MODELS", raising=False)
    monkeypatch.setenv("STRATA_PROFILE_DIR", str(tmp_path / "no-strata"))
    monkeypatch.setenv("UNSLOTH_STUDIO_HOME", str(tmp_path / "no-studio"))
    monkeypatch.setattr(opencode, "supports_v2", lambda: True)
    i18n.set_language("en")
    yield Machine(tmp_path)
    i18n.set_language(None)


def test_a_machine_with_no_engine_model_is_rendered_exactly_as_before(machine, monkeypatch):
    def files() -> tuple[str, str]:
        machine.render()
        return machine.opencode.read_text(encoding="utf-8"), machine.codex.read_text(encoding="utf-8")

    with monkeypatch.context() as without_the_feature:
        without_the_feature.setattr(local_providers, "declared", lambda home: None)
        today = files()
    assert files() == today
    machine.declare("models:\n  - {name: own, start: [x], health: 'http://127.0.0.1:1/h', opencode_model: l/own}\n")
    assert files() == today
    assert local_providers.coverage(machine.home) == []


def test_each_engine_model_is_a_local_provider_and_never_the_default(machine):
    machine.declare(MODELS)
    opencode_file, codex_file = machine.render()
    assert opencode_file["model"] == "anthropic/claude" and "default_model" not in opencode_file
    assert sorted(opencode_file["providers"]) == ["mine", "nexgen-local-tiny"]  # Strata and Unsloth get none
    assert opencode_file["providers"]["nexgen-local-tiny"] == {
        "name": "tiny (llama.cpp, this computer)", "package": "@opencode/ai/providers/openai-compatible",
        "settings": {"baseURL": "http://127.0.0.1:8081/v1"},
        "models": {"tiny": {"name": "tiny", "limit": {"context": 32768, "output": 8192}}}}
    assert "nexgen-local-big" not in opencode_file["providers"]
    assert "nexgen-local-open" not in opencode_file["providers"]
    assert "// mine" in machine.opencode.read_text(encoding="utf-8")
    assert (codex_file["model"], codex_file["model_provider"]) == ("gpt-main", "openai")
    assert "profiles" not in codex_file and "profile" not in codex_file
    assert sorted(codex_file["model_providers"]) == ["mine", "nexgen-local-tiny"]
    assert codex_file["model_providers"]["nexgen-local-tiny"] == {
        "name": "tiny (llama.cpp, this computer)", "base_url": "http://127.0.0.1:8081/v1", "wire_api": "responses"}
    assert codex_file["model_providers"]["mine"]["name"] == "kept"
    assert machine.renderer.pending_changes("opencode") == {} == machine.renderer.pending_changes("codex")


def test_a_provider_an_earlier_engine_wrote_for_a_strata_model_is_taken_out(machine):
    machine.opencode.write_text('{"providers": {"nexgen-local-big": {"name": "old"}}}\n', encoding="utf-8")
    machine.declare(MODELS)
    assert sorted(machine.render()[0]["providers"]) == ["nexgen-local-tiny"]


def test_a_file_with_no_default_model_is_not_given_one(machine):
    machine.opencode.write_text("{}\n", encoding="utf-8")
    machine.codex.write_text("", encoding="utf-8")
    machine.declare(MODELS)
    opencode_file, codex_file = machine.render()
    assert "model" not in opencode_file and "model" not in codex_file and "model_provider" not in codex_file


def test_opencode_one_gets_its_own_spelling(machine, monkeypatch):
    monkeypatch.setattr(opencode, "supports_v2", lambda: False)
    machine.declare(MODELS)
    entry = machine.render()[0]["provider"]["nexgen-local-tiny"]
    assert entry["npm"] == "@ai-sdk/openai-compatible"
    assert entry["options"] == {"baseURL": "http://127.0.0.1:8081/v1"}


def test_taking_the_models_out_removes_only_their_providers(machine):
    machine.declare(MODELS)
    machine.render()
    machine.declare("models: []\n")
    opencode_file, codex_file = machine.render()
    assert opencode_file["providers"] == {"mine": {"name": "kept"}}
    assert list(codex_file["model_providers"]) == ["mine"]


def test_a_broken_declaration_leaves_the_providers_as_they_are(machine):
    machine.declare(MODELS)
    before = machine.render()
    machine.declare("models: [")
    assert machine.render() == before


def test_the_plan_says_which_clis_get_the_models_and_which_do_not(machine):
    machine.declare(MODELS.replace("ctx: 32768", "ctx: 8192"))
    everything = local_providers.coverage(machine.home)
    own, lines = everything[:3], everything[3:]
    assert "big" in own[0] and "open" in own[1]  # their settings cannot be read on this pretend machine
    assert own[2].startswith("big, open: no CLI gets a provider")
    assert lines[0].startswith("opencode: yes") and "nexgen-local-tiny/tiny" in lines[0]
    assert "big" not in lines[0]
    assert lines[1].startswith("codex: yes")
    assert lines[2].startswith("codex: tiny") and "25000" in lines[2]
    assert [line.split(":")[0] for line in lines[3:]] == ["claude, claude-desktop", "antigravity", "openclaw, dsh"]
    assert all(": no, " in line for line in lines[3:])
    assert json.dumps(lines)


def test_the_human_plan_prints_the_local_models_lines_only_when_there_are_some(capsys):
    from nexgen_core.cli.plan_view import print_plan
    from nexgen_core.plan import SyncPlan

    i18n.set_language("en")
    plan = SyncPlan(engine_version="1", vault="v", branch=None, commit=None)
    print_plan(plan)
    assert "local models:" not in capsys.readouterr().out and "local_models" not in plan.to_dict()
    plan.local_models = ["opencode: yes"]
    print_plan(plan)
    assert "  local models: opencode: yes" in capsys.readouterr().out
    assert plan.to_dict()["local_models"] == ["opencode: yes"]
    i18n.set_language(None)
