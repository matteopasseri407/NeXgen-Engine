"""`nexgen orca plan` proposes one bot per declared model, and the doctor says what would stop a model."""
# ruff: noqa: F811
from __future__ import annotations

import json
import shlex
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_orca_world import _bot, _run, world  # noqa: E402,F401 - the fixture is used by name
from nexgen_core import local_bots  # noqa: E402
from nexgen_local.models_config import ModelSpec  # noqa: E402
from nexgen_core.team_roles import Role  # noqa: E402

from nexgen_core.checks.local_models_checks import check_local_models  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402


def _declare(world, monkeypatch, *rows: dict) -> None:
    declared = world.tmp_path / "local-models.yaml"
    monkeypatch.setenv("NEXGEN_LOCAL_MODELS", str(declared))
    declared.write_text(json.dumps({"models": list(rows)}), encoding="utf-8")


def _llama(world, name: str, port: int, **more) -> dict:
    model = world.tmp_path / f"{name}.gguf"
    model.write_bytes(b"GGUF")
    return {"name": name, "engine": "llama.cpp", "program": sys.executable, "model": str(model), "port": port, **more}


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_each_declared_model_gets_the_card_of_its_own_bot(world, capsys, monkeypatch):
    _declare(world, monkeypatch, _llama(world, "tiny", _free_port()), _llama(world, "other", _free_port()))
    world.set(bots=[_bot("local-other@pc-1")])

    _, out = _run(capsys, "orca", "plan", "--json")

    steps = {s["id"]: s for s in json.loads(out)["steps"]}
    assert (steps["local-bot:tiny"]["status"], steps["local-bot:tiny"]["who"]) == ("todo", "bot")
    assert steps["local-bot:other"]["status"] == "todo"
    assert steps["local-bot:other"]["command"] == "nexgen team adopt --bot x --role local-other"
    command = shlex.split(steps["local-bot:tiny"]["command"])
    assert command[:4] == ["orca", "bot", "create", "--offer"]
    assert command[command.index("--name") + 1] == "Local tiny pc-1"
    assert command[command.index("--agent") + 1] == "opencode"
    rules = command[command.index("--does") + 1]
    for rule in ("`nexgen local status --json`", "`nexgen local use tiny --json`",
                 "Save durable facts to the Vault without being asked", "Secrets never go in chat",
                 "nexgen-local-tiny/tiny"):
        assert rule in rules, rule
    assert not any(args[:2] == ["bot", "create"] for args in world.calls())  # a plan proposes nothing by itself


def test_no_declaration_no_bot_step(world, capsys, monkeypatch):
    monkeypatch.delenv("NEXGEN_LOCAL_MODELS", raising=False)

    _, out = _run(capsys, "orca", "plan", "--json")

    assert not any(s["id"].startswith("local") for s in json.loads(out)["steps"])


def test_local_bot_step_without_an_orca_state_keeps_its_create_offer(world, monkeypatch):
    spec = ModelSpec(name="tiny", start=(), stop=None, health="", opencode_model="local/tiny", note="",
                     start_timeout=1)
    template = Role("local", "Local", "p", "here", "light", "s", (), (), (), (), (), "local")
    monkeypatch.setattr(local_bots, "_declared", lambda: [spec])
    monkeypatch.setattr(local_bots.team_plan, "build_plan", lambda *a: [{"exists": False}])

    step = local_bots.bot_steps(template, None, world.tmp_path / "vault", "pc-1")[0]

    assert step["status"] == "todo" and step["command"].startswith("orca bot create --offer")


def test_existing_local_model_bot_is_an_adoption_step(world, capsys, monkeypatch):
    spec = ModelSpec(name="tiny", start=(), stop=None, health="", opencode_model="local/tiny", note="",
                     start_timeout=1, chat="opencode-adapter", bot="Modello Locale")
    monkeypatch.setattr(local_bots, "_declared", lambda: [spec])
    world.set(bots=[{"id": "local-existing", "name": "Modello Locale"}])

    _, out = _run(capsys, "orca", "plan", "--json")

    steps = {s["id"]: s for s in json.loads(out)["steps"]}
    step = steps["local-bot:tiny"]
    assert step["status"] == "todo"
    assert step["command"] == "nexgen team adopt --bot 'Modello Locale' --role local-tiny"
    code, reply = _run(capsys, "team", "adopt", "--bot", "Modello Locale", "--role", "local-tiny", "--dry-run", "--json")
    assert code == 0 and json.loads(reply)["role"] == "local-tiny"


def test_unique_model_name_in_existing_bot_is_an_adoption_step(world, capsys, monkeypatch):
    spec = ModelSpec(name="qwen4-uncensored", start=(), stop=None, health="", opencode_model="local/qwen4-uncensored",
                     note="", start_timeout=1)
    monkeypatch.setattr(local_bots, "_declared", lambda: [spec])
    world.set(bots=[{"id": "uncensored", "name": "Modello Locale Uncensored"}])

    _, out = _run(capsys, "orca", "plan", "--json")

    step = {s["id"]: s for s in json.loads(out)["steps"]}["local-bot:qwen4-uncensored"]
    assert step["command"] == "nexgen team adopt --bot 'Modello Locale Uncensored' --role local-qwen4-uncensored"


def test_real_local_bot_names_do_not_collide_on_prefix(world, capsys, monkeypatch):
    specs = [
        ModelSpec(name="strata", start=(), stop=None, health="", opencode_model="nexgen-local-strata/model",
                  note="", start_timeout=1, chat="opencode-adapter", bot="Modello Locale"),
        ModelSpec(name="qwen4-uncensored", start=(), stop=None, health="",
                  opencode_model="nexgen-local-qwen4-uncensored/model", note="", start_timeout=1),
    ]
    monkeypatch.setattr(local_bots, "_declared", lambda: specs)
    world.set(bots=[
        {"id": "strata-bot", "name": "Modello Locale",
         "specialty": "Bot locale del PC fisso: un solo modello servito da Strata su questa macchina."},
        {"id": "uncensored-bot", "name": "Modello Locale Uncensored",
         "specialty": "Bot locale del PC fisso: un solo modello qwen4-uncensored su questa macchina."},
    ])

    _, out = _run(capsys, "orca", "plan", "--json")

    steps = {step["id"]: step for step in json.loads(out)["steps"]}
    assert steps["local-bot:strata"]["command"] == (
        "nexgen team adopt --bot 'Modello Locale' --role local-strata")
    assert steps["local-bot:qwen4-uncensored"]["command"] == (
        "nexgen team adopt --bot 'Modello Locale Uncensored' --role local-qwen4-uncensored")
    assert not any(args[:2] == ["bot", "create"] for args in world.calls())


def test_unique_model_token_in_bot_specialty_is_a_candidate(world, capsys, monkeypatch):
    spec = ModelSpec(name="qwen4-uncensored", start=(), stop=None, health="",
                     opencode_model="nexgen-local-qwen4-uncensored/model", note="", start_timeout=1)
    monkeypatch.setattr(local_bots, "_declared", lambda: [spec])
    world.set(bots=[{"id": "model-bot", "name": "Local assistant",
                     "specialty": "This bot chats with qwen4-uncensored running on this computer."}])

    _, out = _run(capsys, "orca", "plan", "--json")

    step = {item["id"]: item for item in json.loads(out)["steps"]}["local-bot:qwen4-uncensored"]
    assert step["command"] == "nexgen team adopt --bot 'Local assistant' --role local-qwen4-uncensored"


def test_ambiguous_model_name_keeps_the_create_proposal(world, capsys, monkeypatch):
    spec = ModelSpec(name="qwen4-uncensored", start=(), stop=None, health="", opencode_model="local/qwen4-uncensored",
                     note="", start_timeout=1)
    monkeypatch.setattr(local_bots, "_declared", lambda: [spec])
    world.set(bots=[{"id": "one", "name": "Modello Locale Uncensored"},
                    {"id": "two", "name": "Uncensored assistant"}])

    _, out = _run(capsys, "orca", "plan", "--json")

    step = {s["id"]: s for s in json.loads(out)["steps"]}["local-bot:qwen4-uncensored"]
    assert step["command"].startswith("orca bot create --offer")


def test_the_doctor_names_a_missing_model_file(world, monkeypatch):
    row = _llama(world, "tiny", _free_port())
    row["model"] = str(world.tmp_path / "gone.gguf")
    _declare(world, monkeypatch, row)

    outcome = check_local_models()

    assert outcome.severity == Severity.WARN and "gone.gguf" in outcome.message


def test_the_doctor_names_a_missing_program(world, monkeypatch):
    _declare(world, monkeypatch, _llama(world, "tiny", _free_port()) | {"program": "no-such-llama-server"})

    outcome = check_local_models()

    assert outcome.severity == Severity.WARN and "no-such-llama-server" in outcome.message


def test_the_doctor_says_when_something_else_holds_a_models_port(world, monkeypatch):
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        _declare(world, monkeypatch, _llama(world, "tiny", other.getsockname()[1]))

        outcome = check_local_models()

    assert outcome.severity == Severity.WARN and "taken by something else" in outcome.message


def test_the_doctor_is_green_on_a_model_that_is_down_with_a_free_port(world, monkeypatch):
    _declare(world, monkeypatch, _llama(world, "tiny", _free_port()))

    assert check_local_models().severity == Severity.OK
