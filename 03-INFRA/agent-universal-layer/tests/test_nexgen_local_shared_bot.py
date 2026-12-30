"""One Orca bot, two local models: Strata's and one started by the person's own commands, each behind its gate."""
from __future__ import annotations

import hashlib
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from local_engines_box import Box, answers  # noqa: E402

from nexgen_core import i18n, key_files, local_bots, local_chat  # noqa: E402
from nexgen_core.checks.local_bot_checks import check_local_bots  # noqa: E402
from nexgen_core.checks.local_models_checks import check_local_models  # noqa: E402
from nexgen_core.mcp_render import local_providers  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402
from nexgen_core.team_roles import Role  # noqa: E402
from nexgen_local import gate, video_memory  # noqa: E402
from nexgen_local.models_config import GateSpec, ModelsConfigError, ModelSpec, load_models  # noqa: E402

BOT = "Modello Locale"
OWN_ID = "mio/modello-libero"


@pytest.fixture
def box(tmp_path, monkeypatch):
    i18n.set_language("en")
    made = Box(tmp_path, monkeypatch)
    yield made
    made.close()
    i18n.set_language(None)


class _Renderer:
    def __init__(self, home: Path) -> None:
        self.home = home

    def _backup_and_write(self, path: Path, content: str) -> None:
        path.parent.mkdir(exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _strata(box: Box, **more) -> dict:
    return box.strata_row("big", "app-1", "qwen-big", chat="opencode-adapter", bot=BOT,
                          gate={"port": box.port()}, **more)


def _own(box: Box, **more) -> dict:
    """An entry with the person's own commands, over the box's pretend server."""
    port = box.port()
    quit_it = f"import urllib.request; urllib.request.urlopen('http://127.0.0.1:{port}/quit', timeout=5).read()"
    row = {
        "name": "libero", "health": f"http://127.0.0.1:{port}/health", "opencode_model": OWN_ID,
        "start": [sys.executable, str(box.tmp / "server.py"), "--port", str(port), "--alias", "modello-libero"],
        "stop": [sys.executable, "-c", quit_it], "start_timeout_seconds": 30,
        "model": "modello-libero", "ctx": 32768, "chat": "opencode-adapter", "bot": BOT, "gate": {"port": box.port()},
        **more,
    }
    return {key: value for key, value in row.items() if value is not None}


def _folder(home: Path) -> Path:
    folder = home / ".orca" / "bots" / "locale"
    folder.mkdir(parents=True)
    (folder / "bot.json").write_text(json.dumps({"name": BOT}), encoding="utf-8")
    return folder


def _synced(box: Box, *rows: dict) -> tuple[Path, dict]:
    box.declare(*rows)
    folder = _folder(box.home)
    local_chat.write_locks(_Renderer(box.home), v2=True, write=True)
    return folder, json.loads((folder / ".opencode" / "opencode.json").read_text(encoding="utf-8"))


def _resolved(lock: dict, model_id: str) -> tuple[dict, str]:
    """What OpenCode sends for `provider/model`: model settings laid over the provider's, and the server's name."""
    provider, asked = model_id.split("/", 1)
    entry = lock["providers"][provider]
    model = entry["models"][asked]
    return {**entry["settings"], **model.get("settings", {})}, model.get("modelID", asked)


def test_one_bot_lists_both_models_each_on_the_port_of_its_gate(box: Box):
    strata, own = _strata(box, aliases=["strata/strata"]), _own(box)

    _, lock = _synced(box, strata, own)

    assert lock["model"] == "nexgen-local-big/qwen-big" == lock["agents"][lock["default_agent"]]["model"]
    for model_id, row, served in (
        ("nexgen-local-big/qwen-big", strata, "qwen-big"), ("local/big", strata, "qwen-big"),
        ("strata/strata", strata, "qwen-big"),
        (OWN_ID, own, "modello-libero"), ("local/libero", own, "modello-libero"),
    ):
        settings, sent = _resolved(lock, model_id)
        assert (settings["baseURL"], sent) == (f"http://127.0.0.1:{row['gate']['port']}/v1", served), model_id
    mine = lock["providers"]["mio"]["models"]["modello-libero"]
    assert mine["limit"]["context"] == 32768 and mine["capabilities"] == {"tools": False}
    assert lock["providers"]["mio"]["name"].startswith("libero")


@pytest.mark.parametrize("strata_first", [True, False])
def test_stratas_key_never_reaches_the_other_models_server(box: Box, strata_first):
    rows = [_strata(box, aliases=["strata/strata"]), _own(box)]

    _, lock = _synced(box, *(rows if strata_first else reversed(rows)))

    for model_id in (OWN_ID, "local/libero"):
        assert not _resolved(lock, model_id)[0].get("apiKey"), model_id
    for model_id in ("nexgen-local-big/qwen-big", "local/big", "strata/strata"):
        assert _resolved(lock, model_id)[0]["apiKey"] == key_files.reference("STRATA_API_KEY"), model_id


def test_only_the_declared_local_providers_are_allowed_in_the_bot(box: Box):
    _, lock = _synced(box, _strata(box), _own(box, aliases=["altro/nome"]))

    allowed = [rule["resource"] for rule in lock["policies"]
               if rule["action"] == "provider.use" and rule["effect"] == "allow"]
    assert lock["policies"][0] == {"action": "provider.use", "resource": "*", "effect": "deny"}
    assert set(allowed) == set(lock["providers"]) == {"nexgen-local-big", "local", "mio", "altro"}
    for provider, entry in lock["providers"].items():
        for asked in entry["models"]:
            assert urlparse(_resolved(lock, f"{provider}/{asked}")[0]["baseURL"]).hostname == "127.0.0.1"


@pytest.mark.parametrize("field, value", [
    ("opencode_model", "openai/gpt-5"), ("opencode_model", "openrouter/qwen"), ("opencode_model", "senza-fornitore"),
    ("aliases", ["anthropic/claude"]),
])
def test_a_cloud_provider_cannot_be_declared_for_the_bot(box: Box, field, value):
    box.declare(_own(box, **{field: value}))

    with pytest.raises(ModelsConfigError, match=field):
        load_models()


@pytest.mark.parametrize("field", ["model", "ctx", "gate"])
def test_an_own_commands_chat_entry_without_it_says_which_field_is_missing(box: Box, field):
    box.declare(_own(box, **{field: None}))

    with pytest.raises(ModelsConfigError, match=f"`{field}`"):
        load_models()


def test_without_chat_an_own_commands_entry_takes_none_of_the_chat_fields(box: Box):
    box.declare(_own(box, chat=None))

    with pytest.raises(ModelsConfigError, match="unknown fields: bot, ctx, model"):
        load_models()


def test_two_models_of_a_bot_cannot_claim_the_same_id(box: Box):
    box.declare(_strata(box, aliases=["strata/strata"]), _own(box, aliases=["strata/strata"]))

    with pytest.raises(ModelsConfigError, match="strata/strata"):
        load_models()


def test_no_cli_but_the_bot_gets_the_own_commands_model(box: Box):
    box.declare(_strata(box), _own(box))

    specs = local_providers.declared(box.home)
    _, providers = local_providers.opencode_change({}, specs, v2=True)

    assert list(providers) == ["nexgen-local-big"] and local_providers.codex_entries(specs) == {}
    lines = local_providers.coverage(box.home)
    assert not any(line.startswith(("opencode: yes", "codex: yes")) for line in lines)
    assert any("32768" in line for line in lines) and any(OWN_ID in line for line in lines)


def test_the_doctor_reads_the_shared_file_and_names_it_when_it_is_old(box: Box):
    folder, _ = _synced(box, _strata(box), _own(box))
    spec_list = load_models()

    assert check_local_bots(box.home).severity == Severity.OK
    assert "libero" not in check_local_models().message and "libero" not in check_local_bots(box.home).message
    assert all(local_chat.locked(box.home, spec, spec_list) for spec in spec_list)

    box.declare(_strata(box), _own(box, ctx=16000))
    assert check_local_bots(box.home).severity == Severity.WARN
    local_chat.write_locks(_Renderer(box.home), v2=True, write=True)
    assert check_local_bots(box.home).severity == Severity.OK


def test_one_bot_gets_one_card_and_one_pin(box: Box, monkeypatch):
    box.declare(_strata(box), _own(box))
    monkeypatch.setattr(local_bots.team_plan, "build_plan", lambda *a: [{"exists": False}])
    monkeypatch.setattr(local_bots.team_plan, "offer_command", lambda role, host: ["offer", role.name, "--json"])
    monkeypatch.setattr(local_bots, "resolve_home", lambda: box.home)

    steps = local_bots.bot_steps(Role("local", "Local", "p", "here", "light", "s", (), (), (), (), (), "local"),
                                 None, box.tmp, "pc-1")

    assert [step["id"] for step in steps] == ["local-bot:big", "local-lock:big"]


#: Start of the sha256 of the file of a bot with one model, as written before a bot could list two.
ONE_MODEL = {
    "big": "c48003e17778f185",
    "open": "e545d1829c1a8669",
}


def test_with_one_model_the_bot_file_is_byte_for_byte_what_it_was(tmp_path):
    base = dict(start=(), stop=None, health="", note="", start_timeout=1, chat="opencode-adapter")
    specs = [
        ModelSpec(name="big", opencode_model="nexgen-local-big/qwen-big", port=18500, engine="strata",
                  served_model="qwen-big", ctx=262144, api_key_env="STRATA_API_KEY", aliases=("strata/strata",), **base),
        ModelSpec(name="open", opencode_model="nexgen-local-open/Org/M:Q4", port=18501, engine="unsloth",
                  served_model="Org/M:Q4", ctx=1000, api_key_env="UNSLOTH_API_KEY", sampling=(("top_k", 20),),
                  gate=GateSpec(port=18502), **base),
    ]
    for spec in specs:
        text = json.dumps(local_chat.lock_document([spec]), indent=2)
        text = text.replace(json.dumps(key_files.reference(spec.api_key_env))[1:-1], "KEY-FILE")
        assert hashlib.sha256(text.encode()).hexdigest()[:16] == ONE_MODEL[spec.name], spec.name


# --- the two behind the gate ------------------------------------------------------------------------------


def _ask(port: int) -> tuple[int, dict, dict]:
    """One completion at a gate: status, headers and body."""
    request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=b'{"messages": []}',
                                     headers={"Content-Type": "application/json"}, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=60) as reply:
            return reply.status, dict(reply.headers), json.loads(reply.read())
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), json.loads(exc.read())


@pytest.fixture
def gated(box: Box, monkeypatch):
    strata, own = _strata(box), _own(box)
    box.declare(strata, own)
    monkeypatch.setattr(video_memory, "game_running", lambda names: "")
    monkeypatch.setattr(video_memory, "wait_for_memory", lambda need: "")
    specs = load_models()
    stop = threading.Event()
    thread = threading.Thread(target=gate.serve, args=(specs, stop), kwargs={"say": lambda line: None}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not all(gate.answers(spec.gate.port, spec.name) for spec in specs) and time.monotonic() < deadline:
        time.sleep(0.05)
    yield specs, strata, own
    stop.set()
    thread.join(10)


def test_the_model_asked_for_starts_and_the_other_stops_first(gated):
    specs, strata, own = gated

    assert not answers(strata["port"]) and not answers(_port(own))
    assert _ask(strata["gate"]["port"])[0] == 200 and answers(strata["port"])
    assert _ask(own["gate"]["port"])[0] == 200
    assert answers(_port(own)) and not answers(strata["port"])
    assert _ask(strata["gate"]["port"])[0] == 200
    assert answers(strata["port"]) and not answers(_port(own))
    rows = gate.status(specs).payload["models"]
    assert [(row["name"], row["listening"]) for row in rows] == [("big", True), ("libero", True)]


def test_with_a_game_open_the_sentence_comes_back_once_and_nothing_starts(gated, monkeypatch):
    _, strata, own = gated
    monkeypatch.setattr(video_memory, "game_running", lambda names: "forzahorizon6")
    i18n.set_language("it")

    for row, port in ((strata, strata["port"]), (own, _port(own))):
        status, headers, body = _ask(row["gate"]["port"])

        assert status == 503 and headers.get("x-should-retry") == "false"
        assert body["error"]["message"].startswith("scheda video occupata")
        assert not answers(port)


def _port(own: dict) -> int:
    return urlparse(own["health"]).port
