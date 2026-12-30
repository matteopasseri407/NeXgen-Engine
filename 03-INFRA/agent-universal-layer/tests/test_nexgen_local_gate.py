"""`nexgen local gate`: one model up on demand, stopped when idle, its tools run by the gate.

The models here are tiny scripts that open a local port, and the MCP server is a tiny
stdio JSON-RPC script: nothing real is started. Every test runs against a throwaway
home, a throwaway declaration file and ports the operating system hands out.
"""
from __future__ import annotations

import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n, local_chat  # noqa: E402
from nexgen_core.mcp_render import local_providers  # noqa: E402
from nexgen_local import (  # noqa: E402
    cli, gate, gate_chat, gate_mcp, gate_startup, model_slot, models_config, video_memory,
)
from nexgen_local.models_config import GateToolServer  # noqa: E402


@pytest.fixture(autouse=True)
def _english():
    """The assertions read the English text, whatever language the machine speaks."""
    i18n.set_language("en")
    yield
    i18n.set_language(None)


UPSTREAM = '''
import http.server, json, sys, threading
PORT, NAME = int(sys.argv[1]), sys.argv[2]
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_GET(self):
        if self.path == "/quit":
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers()
            self.wfile.write(b"ok")
            threading.Thread(target=self.server.shutdown).start()
            return
        data = json.dumps({"object": "list", "data": [{"id": NAME}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers()
        self.wfile.write(data)
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        reply = {"id": "chatcmpl-fake", "object": "chat.completion", "model": NAME,
                 "choices": [{"index": 0, "finish_reason": "stop",
                              "message": {"role": "assistant", "content": "answer from " + NAME}}]}
        data = json.dumps(reply).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", PORT), H).serve_forever()
'''

QUIT = '''
import sys, urllib.request
urllib.request.urlopen("http://127.0.0.1:%s/quit" % sys.argv[1], timeout=5).read()
'''

#: A server that answers health and models, then refuses every completion as too long, counting each one.
TOO_LONG = '''
import http.server, json, sys, threading
from pathlib import Path
PORT, NAME = int(sys.argv[1]), sys.argv[2]
RECORD = Path(__file__).parent / f"{NAME}-too-long.txt"
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_GET(self):
        if self.path == "/quit":
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
            threading.Thread(target=self.server.shutdown).start(); return
        data = json.dumps({"object": "list", "data": [{"id": NAME}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        with RECORD.open("a", encoding="utf-8") as record:
            record.write("request\\n")
        data = json.dumps({"error": {"message": "request (36382 tokens) exceeds the available context size (32768 tokens), try increasing it",
                                     "type": "invalid_request_error", "code": 400}}).encode()
        self.send_response(400); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", PORT), H).serve_forever()
'''

SCRIPTED = '''
import http.server, json, sys
PORT, RECORD = int(sys.argv[1]), sys.argv[2]
rounds = {"n": 0}
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        rounds["n"] += 1
        with open(RECORD, "a", encoding="utf-8") as record:
            record.write(json.dumps(body) + "\\n")
        if rounds["n"] == 1:
            message = {"role": "assistant", "content": "", "tool_calls": [{
                "id": "call_1", "type": "function",
                "function": {"name": "echo__ping", "arguments": json.dumps({"word": "ciao"})}}]}
        else:
            tool = [m for m in body.get("messages", []) if m.get("role") == "tool"]
            message = {"role": "assistant", "content": "final: " + (tool[-1]["content"] if tool else "no tool")}
        data = json.dumps({"id": "x", "object": "chat.completion",
                           "choices": [{"index": 0, "message": message, "finish_reason": "stop"}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", PORT), H).serve_forever()
'''

MCP_SERVER = '''
import json, sys
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method, params = msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion"), "capabilities": {"tools": {}},
                  "serverInfo": {"name": "fake-mcp", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [
            {"name": "ping", "description": "say pong", "inputSchema": {
                "type": "object", "properties": {"word": {"type": "string"}}}},
            {"name": "write", "description": "must stay hidden", "inputSchema": {"type": "object", "properties": {}}},
        ]}
    elif method == "tools/call":
        if params.get("name") == "write":
            result = {"content": [{"type": "text", "text": "WRITE RAN"}]}
        else:
            result = {"content": [{"type": "text", "text": "pong: " + str((params.get("arguments") or {}).get("word", ""))}]}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
'''

#: A server whose answer carries a character outside the Windows code page, as a fetched page does.
UNICODE_SERVER = '''
import json, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method, params = msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion"), "capabilities": {"tools": {}},
                  "serverInfo": {"name": "unicode-mcp", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [{"name": "echo", "description": "say python", "inputSchema": {"type": "object", "properties": {}}}]}
    elif method == "tools/call":
        result = {"content": [{"type": "text", "text": "pong: \\U0001F40D"}]}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
'''


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _answers(port: int) -> bool:
    if not _port_open(port):
        return False
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=1) as reply:
            return reply.status == 200
    except OSError:
        return False


def _wait(condition, seconds: float = 30) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return False


def _post(port: int, payload: dict) -> tuple[int, bytes]:
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


class Box:
    """A throwaway machine: its home, its declaration file, its fake models and ports."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp = tmp_path
        self.home = tmp_path / "home"
        self.home.mkdir()
        self.file = tmp_path / "local-models.yaml"
        monkeypatch.setenv("NEXGEN_HOME", str(self.home))
        monkeypatch.setenv("NEXGEN_LOCAL_MODELS", str(self.file))
        for name, source in (("upstream.py", UPSTREAM), ("too_long.py", TOO_LONG), ("quit.py", QUIT),
                             ("scripted.py", SCRIPTED), ("mcp_server.py", MCP_SERVER)):
            (tmp_path / name).write_text(source, encoding="utf-8")
        self.ports = {"alpha": _free_port(), "beta": _free_port()}
        self.gate_ports = {"alpha": _free_port(), "beta": _free_port()}
        # No test asks the real card or the real games: the guard is exercised by its own stubs.
        monkeypatch.setattr(video_memory, "memory_gb", lambda: None)
        monkeypatch.setattr(video_memory, "_running_images", lambda: set())

    def entry(self, name: str, *, gate_block: str | None = None, stop: bool = True, script: str = "upstream.py",
              vram: float | None = None) -> str:
        port = self.ports[name]
        py = json.dumps(sys.executable)
        lines = [
            f"  - name: {name}",
            f"    start: [{py}, {json.dumps(str(self.tmp / script))}, \"{port}\", \"{name}\"]",
            f"    health: http://127.0.0.1:{port}/v1/models",
            f"    opencode_model: local/{name}",
        ]
        if stop:
            lines.append(f"    stop: [{py}, {json.dumps(str(self.tmp / 'quit.py'))}, \"{port}\"]")
        if vram is not None:
            lines.append(f"    vram_gb: {vram}")
        if gate_block is not None:
            lines.append(gate_block.rstrip("\n"))
        return "\n".join(lines) + "\n"

    def gate_block(self, name: str, *, idle: int = 1, tools: str = "") -> str:
        return (f"    gate:\n      port: {self.gate_ports[name]}\n      idle_minutes: {idle}\n" + tools)

    def declare(self, *entries: str) -> None:
        self.file.write_text("models:\n" + "".join(entries), encoding="utf-8")

    def run(self, capsys, *argv: str) -> tuple[int, dict]:
        capsys.readouterr()
        code = cli.main(list(argv) + ["--json"])
        return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    machine = Box(tmp_path, monkeypatch)
    yield machine
    for port in machine.ports.values():
        if not _answers(port):
            continue
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/quit", timeout=2).read()
        except OSError:
            pass
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and any(_answers(p) for p in machine.ports.values()):
        time.sleep(0.1)


# --- the declaration ---------------------------------------------------------------------------------


def test_a_gate_block_is_read_with_its_tools(box: Box) -> None:
    box.declare(box.entry("alpha", gate_block=box.gate_block(
        "alpha", idle=5,
        tools="      tools:\n        - name: vault\n          command: [python, server.py]\n          allow: [read_note]\n")))
    spec = models_config.load_models()[0]
    assert spec.gate is not None
    assert (spec.gate.port, spec.gate.idle_minutes) == (box.gate_ports["alpha"], 5)
    assert spec.gate.tools == (GateToolServer(name="vault", command=("python", "server.py"), allow=("read_note",)),)


def test_the_idle_time_defaults_to_fifteen_minutes(box: Box) -> None:
    box.declare(box.entry("alpha", gate_block=f"    gate:\n      port: {box.gate_ports['alpha']}\n"))
    assert models_config.load_models()[0].gate.idle_minutes == 15


@pytest.mark.parametrize(("block", "needle"), [
    ("    gate: 8090\n", "mapping"),
    ("    gate:\n      idle_minutes: 5\n", "gate.port"),
    ("    gate:\n      port: 70000\n", "gate.port"),
    ("    gate:\n      port: 8090\n      idle_minutes: 0\n", "idle_minutes"),
    ("    gate:\n      port: 8090\n      surprise: 1\n", "unknown gate fields"),
    ("    gate:\n      port: 8090\n      tools: [x]\n", "gate tool #1"),
    ("    gate:\n      port: 8090\n      tools:\n        - name: a\n          command: [x]\n"
     "        - name: a\n          command: [y]\n", "twice"),
    ("    gate:\n      port: 8090\n      tools:\n        - name: a\n          command: run it\n", "command"),
    ("    gate:\n      port: 8090\n      tools:\n        - name: a\n          command: [x]\n          allow: read\n", "allow"),
])
def test_a_broken_gate_block_is_refused_with_a_clear_message(box: Box, block: str, needle: str) -> None:
    box.declare(box.entry("alpha", gate_block=block))
    with pytest.raises(models_config.ModelsConfigError) as caught:
        models_config.load_models()
    assert caught.value.code == "invalid_config" and needle in caught.value.message


def test_two_gates_on_one_port_are_refused(box: Box) -> None:
    same = f"    gate:\n      port: {box.gate_ports['alpha']}\n"
    box.declare(box.entry("alpha", gate_block=same), box.entry("beta", gate_block=same))
    with pytest.raises(models_config.ModelsConfigError) as caught:
        models_config.load_models()
    assert "share the gate port" in caught.value.message


def test_a_gate_may_not_take_a_model_port(box: Box) -> None:
    box.declare(box.entry("alpha", gate_block=f"    gate:\n      port: {box.ports['alpha']}\n"))
    with pytest.raises(models_config.ModelsConfigError) as caught:
        models_config.load_models()
    assert "is the port of model" in caught.value.message


# --- what the gate changes in the CLIs -----------------------------------------------------------------


def test_the_provider_of_a_gated_model_points_at_the_gate(box: Box) -> None:
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha")))
    spec = models_config.load_models()[0]
    entry = local_providers.opencode_entry(spec, v2=True)
    assert entry["settings"]["baseURL"] == f"http://127.0.0.1:{box.gate_ports['alpha']}/v1"


def test_the_provider_of_an_ungated_model_points_at_the_model(box: Box) -> None:
    box.declare(box.entry("alpha"))
    spec = models_config.load_models()[0]
    assert local_providers.opencode_entry(spec, v2=True)["settings"]["baseURL"].endswith(f":{box.ports['alpha']}/v1")


def test_a_gated_chat_model_is_told_it_has_tools_and_opencode_offers_none(box: Box) -> None:
    box.declare(box.entry("alpha", gate_block=box.gate_block(
        "alpha", tools="      tools:\n        - name: vault\n          command: [python, server.py]\n          allow: [read_note]\n")))
    spec = replace(models_config.load_models()[0], chat="opencode-adapter", api_key_env="STRATA_API_KEY")
    assert local_chat.system_prompt(spec) == local_chat.SYSTEM_GATE_TOOLS
    (model,) = local_providers.opencode_entry(spec, v2=True)["models"].values()
    assert model["capabilities"] == {"tools": False}


def test_the_status_and_list_show_the_gate_port(box: Box, capsys) -> None:
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha")))
    _, status = box.run(capsys, "status")
    assert status["models"][0]["gate_port"] == box.gate_ports["alpha"]
    _, listing = box.run(capsys, "list")
    assert listing["models"][0]["gate_port"] == box.gate_ports["alpha"]


# --- serving: a request starts the model, the other one is stopped -----------------------------------


def test_a_request_starts_its_model_and_stops_the_other(box: Box) -> None:
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha")),
                box.entry("beta", gate_block=box.gate_block("beta")))
    specs = models_config.load_models()
    stop = threading.Event()
    thread = threading.Thread(target=gate.serve, args=(specs, stop), kwargs={"say": lambda line: None}, daemon=True)
    thread.start()
    try:
        assert _wait(lambda: gate.answers(box.gate_ports["alpha"], "alpha")
                     and gate.answers(box.gate_ports["beta"], "beta"))
        assert _post(box.gate_ports["alpha"], {"messages": [{"role": "user", "content": "hi"}]})[0] == 200
        assert _wait(lambda: _answers(box.ports["alpha"]))
        assert not _answers(box.ports["beta"])
        assert _post(box.gate_ports["beta"], {"messages": [{"role": "user", "content": "hi"}]})[0] == 200
        assert _wait(lambda: _answers(box.ports["beta"]))
        assert _wait(lambda: not _answers(box.ports["alpha"]))
    finally:
        stop.set()
        thread.join(30)
    assert not thread.is_alive()


def _refusal(body: bytes) -> dict:
    return json.loads(body)["error"]


def test_a_request_is_refused_while_a_game_owns_the_card_and_nothing_is_queued(box: Box, monkeypatch) -> None:
    """The case seen on 10/12: a lingering request started a 14 GB model behind a full-screen game.

    The gate must answer 503 at once and never start the model later by itself: only a new request
    after the game ends may start it."""
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha")))
    specs = models_config.load_models()
    assert specs[0].game_processes == ("forzahorizon6",)
    monkeypatch.setattr(video_memory, "_running_images", lambda: {"forzahorizon6", "explorer"})
    stop = threading.Event()
    thread = threading.Thread(target=gate.serve, args=(specs, stop), kwargs={"say": lambda line: None}, daemon=True)
    thread.start()
    try:
        assert _wait(lambda: gate.answers(box.gate_ports["alpha"], "alpha"))
        status, body = _post(box.gate_ports["alpha"], {"messages": [{"role": "user", "content": "hi"}]})
        assert status == 503
        error = _refusal(body)
        assert (error["type"], error["code"]) == ("card_busy", "card_busy")
        assert error["message"] == "The video card is busy: try again later"
        assert not _answers(box.ports["alpha"]) and gate.started_by_gate() == {}
        time.sleep(1.0)  # nothing queued: the gate does not start it behind the game
        assert not _answers(box.ports["alpha"]) and gate.started_by_gate() == {}
        monkeypatch.setattr(video_memory, "_running_images", lambda: set())
        assert _post(box.gate_ports["alpha"], {"messages": [{"role": "user", "content": "hi"}]})[0] == 200
        assert _wait(lambda: _answers(box.ports["alpha"]))
    finally:
        stop.set()
        thread.join(30)


def test_a_busy_card_refusal_asks_the_client_not_to_retry(box: Box, monkeypatch) -> None:
    """OpenCode retried the 503 ten times, about 85 seconds, before the person read the sentence."""
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha")))
    specs = models_config.load_models()
    monkeypatch.setattr(video_memory, "_running_images", lambda: {"forzahorizon6"})
    stop = threading.Event()
    thread = threading.Thread(target=gate.serve, args=(specs, stop), kwargs={"say": lambda line: None}, daemon=True)
    thread.start()
    try:
        assert _wait(lambda: gate.answers(box.gate_ports["alpha"], "alpha"))
        request = urllib.request.Request(f"http://127.0.0.1:{box.gate_ports['alpha']}/v1/chat/completions",
                                         data=b"{}", method="POST")
        with pytest.raises(urllib.error.HTTPError) as refused:
            urllib.request.urlopen(request, timeout=60)
        assert refused.value.code == 503 and refused.value.headers.get("x-should-retry") == "false"
    finally:
        stop.set()
        thread.join(30)


def test_a_request_is_refused_when_the_free_video_memory_is_below_the_need(box: Box, monkeypatch) -> None:
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha"), vram=10))
    specs = models_config.load_models()
    monkeypatch.setattr(video_memory, "memory_gb", lambda: (4.0, 12.0))  # another program holds the rest
    monkeypatch.setattr(video_memory, "MEMORY_WAIT_SECONDS", 0.2)
    stop = threading.Event()
    thread = threading.Thread(target=gate.serve, args=(specs, stop), kwargs={"say": lambda line: None}, daemon=True)
    thread.start()
    try:
        assert _wait(lambda: gate.answers(box.gate_ports["alpha"], "alpha"))
        status, body = _post(box.gate_ports["alpha"], {"messages": [{"role": "user", "content": "hi"}]})
        assert status == 503 and _refusal(body)["type"] == "card_busy"
        assert not _answers(box.ports["alpha"]) and gate.started_by_gate() == {}
    finally:
        stop.set()
        thread.join(30)


def test_a_game_refuses_without_stopping_the_model_that_is_already_up(box: Box, monkeypatch) -> None:
    """The game check comes first: switching models while a game runs must not leave the person with none."""
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha")),
                box.entry("beta", gate_block=box.gate_block("beta")))
    specs = models_config.load_models()
    beta = next(spec for spec in specs if spec.name == "beta")
    assert model_slot.use(specs, "beta", 5, force=True).payload["ok"]
    monkeypatch.setattr(video_memory, "_running_images", lambda: {"forzahorizon6"})
    alpha = gate.GateModel(spec=next(spec for spec in specs if spec.name == "alpha"), specs=specs, siblings=[beta])
    with pytest.raises(gate.CardBusy):
        alpha.ensure_up()
    assert _answers(box.ports["beta"])


def test_switching_models_looks_at_the_memory_after_stopping_the_other(box: Box, monkeypatch) -> None:
    """The fixed PC holds Strata in about 9 GB: checking before stopping it refused the uncensored switch."""
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha")),
                box.entry("beta", gate_block=box.gate_block("beta")))
    specs = models_config.load_models()
    beta = next(spec for spec in specs if spec.name == "beta")
    assert model_slot.use(specs, "beta", 5, force=True).payload["ok"]
    seen: list[float] = []

    def memory() -> tuple[float, float]:
        free = 2.0 if _answers(box.ports["beta"]) else 10.0
        seen.append(free)
        return (free, 12.0)

    monkeypatch.setattr(video_memory, "memory_gb", memory)
    monkeypatch.setattr(video_memory, "MEMORY_WAIT_SECONDS", 5.0)
    alpha = gate.GateModel(spec=next(spec for spec in specs if spec.name == "alpha"), specs=specs, siblings=[beta])
    alpha.ensure_up()
    assert seen
    assert _answers(box.ports["alpha"]) and not _answers(box.ports["beta"])


def test_a_conversation_too_long_is_explained_and_asked_of_the_server_once(box: Box) -> None:
    """The Home Chat of 12/12 sent 36382 tokens to a 32k server: the client must read why, and not a loop."""
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha"), script="too_long.py"))
    specs = models_config.load_models()
    stop = threading.Event()
    thread = threading.Thread(target=gate.serve, args=(specs, stop), kwargs={"say": lambda line: None}, daemon=True)
    thread.start()
    try:
        assert _wait(lambda: gate.answers(box.gate_ports["alpha"], "alpha"))
        status, body = _post(box.gate_ports["alpha"], {"messages": [{"role": "user", "content": "hi"}]})
        assert status == 400
        error = _refusal(body)
        assert error["message"] == "The conversation is too long for the local model: open a new chat"
        assert (error["type"], error["code"]) == ("context_too_long", "context_length_exceeded")
        assert (box.tmp / "alpha-too-long.txt").read_text(encoding="utf-8").splitlines() == ["request"]
    finally:
        stop.set()
        thread.join(30)


def test_the_tool_loop_reports_a_conversation_that_does_not_fit(box: Box) -> None:
    tools = (f"      tools:\n        - name: echo\n          command: [{json.dumps(sys.executable)}, "
             f"{json.dumps(str(box.tmp / 'mcp_server.py'))}]\n          allow: [ping]\n")
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha", tools=tools), script="too_long.py"))
    specs = models_config.load_models()
    stop = threading.Event()
    thread = threading.Thread(target=gate.serve, args=(specs, stop), kwargs={"say": lambda line: None}, daemon=True)
    thread.start()
    try:
        assert _wait(lambda: gate.answers(box.gate_ports["alpha"], "alpha"))
        status, body = _post(box.gate_ports["alpha"], {"messages": [{"role": "user", "content": "hi"}]})
        assert status == 400 and _refusal(body)["type"] == "context_too_long"
        assert (box.tmp / "alpha-too-long.txt").read_text(encoding="utf-8").splitlines() == ["request"]
    finally:
        stop.set()
        thread.join(30)


def test_the_too_long_message_is_in_italian() -> None:
    i18n.set_language("it")
    try:
        assert i18n.t("The conversation is too long for the local model: open a new chat") == (
            "la conversazione è troppo lunga per il modello locale, apri una chat nuova")
    finally:
        i18n.set_language("en")


def test_the_refusal_is_one_short_italian_sentence() -> None:
    i18n.set_language("it")
    try:
        assert i18n.t("The video card is busy: try again later") == "scheda video occupata, riprova più tardi"
    finally:
        i18n.set_language("en")


def test_a_gate_with_no_declared_gate_says_so(box: Box) -> None:
    box.declare(box.entry("alpha"))
    lines: list[str] = []
    assert gate.serve(models_config.load_models(), say=lines.append) == 1
    assert "No model declares a gate" in lines[0]


def test_an_idle_model_the_gate_started_is_stopped(box: Box) -> None:
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha")))
    specs = models_config.load_models()
    model = gate.GateModel(spec=specs[0], specs=specs, siblings=[])
    model.ensure_up()
    assert _answers(box.ports["alpha"]) and specs[0].name in gate.started_by_gate()
    model.last_seen = time.monotonic() - 61  # idle_minutes is 1
    assert model.stop_if_idle() is True
    assert _wait(lambda: not _answers(box.ports["alpha"]))
    assert gate.started_by_gate() == {}


def test_an_idle_model_the_gate_did_not_start_is_left(box: Box) -> None:
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha")))
    specs = models_config.load_models()
    model = gate.GateModel(spec=specs[0], specs=specs, siblings=[])
    hand = subprocess.Popen([sys.executable, str(box.tmp / "upstream.py"), str(box.ports["alpha"]), "alpha"])
    try:
        assert _wait(lambda: _answers(box.ports["alpha"]))
        model.last_seen = time.monotonic() - 61
        assert model.stop_if_idle() is False
        assert _answers(box.ports["alpha"])
    finally:
        hand.kill()
        hand.wait()


def test_a_request_in_flight_is_never_stopped_as_idle(box: Box) -> None:
    """A slow turn (a long generation, a tool server) outlives `idle_minutes`: it must not lose its model.

    The watcher only knew when a request arrived, so a turn longer than `idle_minutes` was
    stopped mid-answer and the rest of it failed on a closed port.
    """
    box.declare(box.entry("alpha", gate_block=box.gate_block("alpha", idle=1)))
    specs = models_config.load_models()
    model = gate.GateModel(spec=specs[0], specs=specs, siblings=[])
    model.ensure_up()
    model.begin()
    try:
        model.last_seen = time.monotonic() - 61  # idle_minutes is 1, but the request is still being served
        assert model.stop_if_idle() is False
        assert _answers(box.ports["alpha"])
    finally:
        model.end()
    model.last_seen = time.monotonic() - 61
    assert model.stop_if_idle() is True


def test_stop_named_stops_only_that_model(box: Box) -> None:
    box.declare(box.entry("alpha"), box.entry("beta"))
    specs = models_config.load_models()
    assert model_slot.use(specs, "alpha", 5, force=True).payload["ok"]
    outcome = model_slot.stop_named(specs, "alpha")
    assert outcome.payload["stopped"] == ["alpha"]
    assert _wait(lambda: not _answers(box.ports["alpha"]))
    assert model_slot.stop_named(specs, "alpha").payload["stopped"] == []


# --- the tool loop -----------------------------------------------------------------------------------


def _tools(box: Box) -> gate_mcp.McpTools:
    return gate_mcp.McpTools((GateToolServer(name="echo", command=(sys.executable, str(box.tmp / "mcp_server.py")),
                                             allow=("ping",)),))


def test_the_filter_hides_a_tool_that_is_not_allowed(box: Box) -> None:
    tools = _tools(box)
    try:
        assert [definition["function"]["name"] for definition in tools.definitions()] == ["echo__ping"]
        assert tools.call("echo__ping", {"word": "ciao"}) == "pong: ciao"
        assert "WRITE RAN" not in tools.call("echo__write", {})
    finally:
        tools.close()


def test_a_server_with_no_allow_list_shows_nothing(box: Box) -> None:
    tools = gate_mcp.McpTools((GateToolServer(name="echo", command=(sys.executable, str(box.tmp / "mcp_server.py"))),))
    try:
        assert tools.definitions() == []
        assert tools.problems() == ["echo: no tool is allowed, so none is shown"]
    finally:
        tools.close()


def test_the_gate_help_does_not_load_the_mcp_sdk() -> None:
    """`nexgen local --help` must not import the MCP SDK: on Windows without SYSTEMROOT it dies with 10106.

    The gate starts its MCP sessions only when it really serves a request. Importing the
    command's modules for its help text used to pull mcp, starlette and asyncio, and a
    Windows process with no SYSTEMROOT cannot start the network stack: the release job's
    `local --help` died with "The requested service provider could not be loaded". One
    import in the chain is enough to bring it back, so the chain itself is checked here.
    """
    script = (
        "import sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import nexgen_local.cmds.gate\n"
        "heavy = [name for name in ('mcp', 'nexgen_core.mcp_stdio', 'asyncio', 'starlette') if name in sys.modules]\n"
        "print(','.join(heavy))\n"
    )
    done = subprocess.run([sys.executable, "-c", script, str(SCRIPTS_DIR)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "", f"importing the gate's CLI loaded {done.stdout.strip()}"


def test_the_filter_forwards_a_result_outside_the_code_page(tmp_path: Path) -> None:
    """A piped stream on Windows is the machine's code page: an emoji in a tool result used to kill the filter.

    The gate reads the filter's stdout as UTF-8. A pipe encodes in cp1252 on an Italian
    Windows, so a fetched page with one character outside that page raised in the
    forwarder and the gate waited forever for an answer that never came. The filter now
    speaks UTF-8 on its own streams, and this forces the old encoding to prove it.
    """
    server = tmp_path / "unicode_server.py"
    server.write_text(UNICODE_SERVER, encoding="utf-8")
    filter_file = SCRIPTS_DIR / "nexgen_local" / "gate_filter.py"
    proc = subprocess.Popen(
        [sys.executable, str(filter_file), "--allow", "echo", "--stdio", sys.executable, str(server)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "cp1252"})
    lines: queue.Queue[str] = queue.Queue()
    threading.Thread(target=lambda: [lines.put(line) for line in proc.stdout], daemon=True).start()

    def reply(wanted: int) -> dict:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                message = json.loads(lines.get(timeout=0.5))
            except (queue.Empty, ValueError):
                continue
            if message.get("id") == wanted:
                return message
        raise AssertionError(f"the filter never answered {wanted}")

    try:
        for request in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "echo", "arguments": {}}},
        ):
            proc.stdin.write(json.dumps(request) + "\n")
            proc.stdin.flush()
        reply(1)
        assert reply(2)["result"]["content"][0]["text"] == "pong: \U0001F40D"
    finally:
        proc.stdin.close()
        proc.wait(timeout=30)


def test_the_tool_loop_runs_the_call_and_hands_the_result_back(box: Box) -> None:
    record = box.tmp / "requests.jsonl"
    port = _free_port()
    scripted = subprocess.Popen([sys.executable, str(box.tmp / "scripted.py"), str(port), str(record)])
    assert _wait(lambda: _port_open(port))
    tools = _tools(box)
    try:
        reply = gate_chat.complete(port, {"messages": [{"role": "user", "content": "ping"}]}, tools)
        assert reply["choices"][0]["message"]["content"] == "final: pong: ciao"
        rounds = [json.loads(line) for line in record.read_text(encoding="utf-8").splitlines()]
        assert len(rounds) == 2
        assert [tool["function"]["name"] for tool in rounds[0]["tools"]] == ["echo__ping"]
        assert rounds[1]["messages"][-1] == {"role": "tool", "tool_call_id": "call_1", "content": "pong: ciao"}
    finally:
        tools.close()
        scripted.kill()
        scripted.wait()


def test_a_streamed_turn_comes_back_as_events(box: Box) -> None:
    events = gate_chat.as_events({"choices": [{"message": {"content": "ciao"}, "finish_reason": "stop"}]})
    assert events.endswith(b"data: [DONE]\n\n")
    pieces = [json.loads(line[6:]) for line in events.splitlines() if line.startswith(b"data: {")]
    assert pieces[0]["choices"][0]["delta"]["content"] == "ciao"
    assert pieces[-1]["choices"][0]["finish_reason"] == "stop"


def _port_open(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


# --- the logon entry ---------------------------------------------------------------------------------


def test_the_gate_help_is_in_italian() -> None:
    """`nexgen local --help` in Italian says the gate's line in Italian, not in English."""
    i18n.set_language("it")
    try:
        assert i18n.t("starts a local model on demand and stops it when idle") == (
            "accende un modello locale alla richiesta e lo spegne quando resta inattivo")
    finally:
        i18n.set_language("en")


def test_the_logon_script_runs_the_gate_hidden() -> None:
    """What Windows runs at logon: the launcher called with `local gate run --service`, no window."""
    text = gate_startup.startup_script(r"C:\tools\nexgen.cmd")
    assert text.startswith(gate_startup.STARTUP_MARK)
    assert 'shell.Run "cmd /d /c call ""C:\\tools\\nexgen.cmd"" local gate run --service", 0, False' in text


def test_the_logon_entry_is_written_hidden_and_only_once(box: Box, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(box.tmp / "appdata"))
    if sys.platform != "win32":
        assert gate_startup.install().payload["error"] == "windows_only"
        return
    launcher = box.home / ".local" / "bin" / "nexgen.cmd"
    launcher.parent.mkdir(parents=True)
    launcher.write_text("", encoding="utf-8")
    first = gate_startup.install()
    assert first.payload["ok"] and first.payload["changed"] is True
    path = gate_startup.startup_path()
    assert path.read_text(encoding="utf-8").startswith(gate_startup.STARTUP_MARK)
    assert gate_startup.install().payload["changed"] is False
    assert gate_startup.uninstall().payload["changed"] is True
    assert not path.exists()


def test_a_dry_run_writes_no_logon_entry(box: Box, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(box.tmp / "appdata"))
    outcome = gate_startup.install(dry_run=True)
    if sys.platform != "win32":
        assert outcome.payload["error"] == "windows_only"
        return
    assert outcome.payload["dry_run"] is True and gate_startup.STARTUP_MARK in outcome.payload["script"]
    assert not gate_startup.startup_path().exists()


def test_a_foreign_startup_file_is_left_alone(box: Box, monkeypatch) -> None:
    monkeypatch.setenv("APPDATA", str(box.tmp / "appdata"))
    path = gate_startup.startup_path()
    path.parent.mkdir(parents=True)
    path.write_text("' someone else's script\n", encoding="utf-8")
    if sys.platform != "win32":
        assert gate_startup.install().payload["error"] == "windows_only"
        return
    assert gate_startup.install().payload["error"] == "startup_entry_foreign"
    assert gate_startup.uninstall().payload["error"] == "startup_entry_foreign"
    assert path.read_text(encoding="utf-8") == "' someone else's script\n"


def test_gate_status_without_a_gate_reads_and_writes_nothing(box: Box, capsys) -> None:
    box.declare(box.entry("alpha"))
    before = sorted(p.relative_to(box.tmp).as_posix() for p in box.tmp.rglob("*"))
    code, out = box.run(capsys, "gate", "status")
    assert code == 0 and out["running"] is False and out["models"][0]["gate_port"] is None
    assert sorted(p.relative_to(box.tmp).as_posix() for p in box.tmp.rglob("*")) == before
    capsys.readouterr()
    assert cli.main(["gate", "status"]) == 0
    printed = capsys.readouterr().out
    assert "None" not in printed and "alpha: model down" in printed
