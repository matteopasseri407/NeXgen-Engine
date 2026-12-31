"""The local model gate: the one address a client of a local model talks to.

One job: keep one local model up while it is wanted. A model whose entry declares a
`gate` is reached on the gate's port instead of its own; the first request starts it
(stopping the other gated model), each request resets its idle clock, and a watcher
stops it after `idle_minutes` without one, and a game takes the card back at once
(`gate_model`). Before starting anything the gate asks the
card (`video_memory`): while a game owns it, or the free video memory is less than the
model needs, the request is refused at once with 503 `card_busy` and nothing is queued.
For a model whose gate declares `tools` the
gate also runs the tool loop (`gate_chat`), so the model gets the same read-only tools
the Strata bot has without any client offering them.

The gate is one hidden process for every gated model of this machine. It is started at
logon from the Startup folder (`install`), at low priority, and `--service` is what the
logon entry passes. Nothing here opens a window: models start through `model_slot`,
which starts them detached.
"""
from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.processes import detached_kwargs, lower_priority

from . import gate_chat, gate_model, gate_resume, model_process, model_slot, preflight, slot_state
from .gate_mcp import McpTools
from .gate_model import CardBusy, GateError, GateModel, card_busy_message, mark_started, mark_stopped, started_by_gate
from .model_slot import Outcome
from .models_config import ModelSpec

#: The files under the lane's state folder: the gate's own process (what it started is `gate_model`'s).
PROCESS_NAME = "gate-process.json"
#: The Startup entry, its first line the mark that says the file is ours.
STARTUP_NAME = "NeXgen Local Gate.vbs"
STARTUP_MARK = "' NeXgen local gate: starts the local model gate hidden at logon"
#: A request to a model can take as long as a long generation.
FORWARD_TIMEOUT = 3600.0
#: What the gate answers when asked whether it is there.
SERVICE = "nexgen-local-gate"
#: The names of `gate_model` this module hands on: callers and tests reach them through the gate.
__all__ = ["CardBusy", "GateError", "GateModel", "answers", "gate_running", "gated", "mark_started", "mark_stopped",
           "serve", "start", "started_by_gate", "status", "stop"]


def gated(specs: list[ModelSpec]) -> list[ModelSpec]:
    """The models this machine puts behind the gate, in declaration order."""
    return [spec for spec in specs if spec.gate]


# --- the state the gate keeps -------------------------------------------------------------------------


def gate_record() -> dict:
    """The process record of the running gate, or empty: an id alone proves nothing."""
    return slot_state.read(PROCESS_NAME)


def gate_running() -> bool:
    return model_process.is_ours(gate_record())


def _record_process(pid: int) -> None:
    slot_state.write(PROCESS_NAME, {"pid": pid, "started_at": slot_state.now().isoformat(timespec="seconds"),
                                    **model_process.identity(pid)})


def _forget_process() -> None:
    slot_state.forget(PROCESS_NAME)


# --- the HTTP side -----------------------------------------------------------------------------------


def _whole_events(data: bytes) -> int:
    """How many of these bytes are complete events: an event ends at a blank line."""
    return max((data.rfind(mark) + len(mark) for mark in (b"\n\n", b"\r\n\r\n") if mark in data), default=0)


def _last_words(sentence: str) -> bytes:
    """The sentence as the end of the answer being streamed: an error event there is retried by OpenCode."""
    return gate_chat.as_events({"choices": [{"message": {"content": "\n\n" + sentence}}]})


class _Handler(BaseHTTPRequestHandler):
    """Every request of one gated model: start it, pass the request on, reset its clock."""

    protocol_version = "HTTP/1.1"
    server_version = "nexgen-local-gate"

    @property
    def model(self) -> GateModel:
        return self.server.model  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - the name http.server uses
        """Quiet: the gate log holds starts and stops, not one line per request."""

    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def do_PUT(self) -> None:
        self._handle()

    def do_DELETE(self) -> None:
        self._handle()

    def do_OPTIONS(self) -> None:
        self._handle()

    def _path(self) -> str:
        return (self.path.split("?", 1)[0].rstrip("/") or "/")

    def _handle(self) -> None:
        """One request from start to stop: while it runs, the model is not idle."""
        self.model.begin()
        try:
            self._serve()
        finally:
            self.model.end()

    def _serve(self) -> None:
        path = self._path()
        if path == "/health":
            return self._json(200, {"ok": True, "service": SERVICE, "model": self.model.spec.name})
        if self.command == "OPTIONS":
            return self._json(200, {"ok": True})
        if path in ("/v1/models", "/models") and self.command == "GET":
            return self._models()
        body = self._body()
        self._games_seen, self._answered = self.model.games_seen, False
        try:
            self.model.ensure_up()
        except CardBusy:
            return self._card_busy()
        except GateError as exc:
            return self._json(503, {"error": {"message": str(exc), "type": "gate_start_failed"}})
        if self.model.runs_tools and self.command == "POST" and path.endswith("/chat/completions"):
            return self._tool_chat(body)
        return self._forward(body)

    def _card_taken(self) -> bool:
        """Whether a game took the card from the model while this request was being served."""
        return self.model.games_seen != self._games_seen

    def _card_busy(self) -> None:
        self._json(503, {"error": {"message": card_busy_message(), "type": "card_busy", "code": "card_busy"}})

    def _no_answer(self, exc: Exception) -> None:
        """The model's server failed: a game took the card from it, or something is wrong with it."""
        if self._card_taken():
            return self._card_busy()
        self._json(502, {"error": {"message": t("the model did not answer: {error}", error=exc),
                                   "type": "upstream_error"}})

    def _models(self) -> None:
        """The gate's own list: answering it starts nothing."""
        served = self.model.spec.served_model or self.model.spec.name
        self._json(200, {"object": "list", "data": [
            {"id": served, "object": "model", "owned_by": "nexgen-local", "created": 0},
        ]})

    def _read_chunked(self) -> bytes:
        parts: list[bytes] = []
        while True:
            size = int(self.rfile.readline().split(b";", 1)[0].strip() or b"0", 16)
            if size == 0:
                self.rfile.readline()
                return b"".join(parts)
            parts.append(self.rfile.read(size))
            self.rfile.read(2)  # the CRLF after each chunk

    def _body(self) -> bytes:
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            return self._read_chunked()
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length > 0 else b""

    def _json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if payload.get("error", {}).get("code") == "card_busy":  # final for this turn: OpenCode retries a 503 ten times
            self.send_header("x-should-retry", "false")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _too_long(self) -> None:
        """One readable sentence instead of the server's 400, and no second request."""
        self._json(400, {"error": {
            "message": t("The conversation is too long for the local model: open a new chat"),
            "type": "context_too_long", "code": "context_length_exceeded",
        }})

    def _tool_chat(self, body: bytes) -> None:
        """The request runs through the gate's tool loop, then comes back as JSON or as events."""
        try:
            request = json.loads(body or b"{}")
        except ValueError:
            return self._json(400, {"error": {"message": "the request body is not JSON", "type": "invalid_request"}})
        if not isinstance(request, dict):
            return self._json(400, {"error": {"message": "the request body is not a JSON object", "type": "invalid_request"}})
        assert self.model.tools is not None
        try:
            reply = gate_chat.complete(self.model.spec.port, request, self.model.tools)
        except gate_chat.ContextTooLong:
            return self._too_long()
        except (OSError, ValueError, http.client.HTTPException) as exc:
            return self._no_answer(exc)
        if self._card_taken():
            return self._card_busy()
        if not request.get("stream"):
            return self._json(200, reply)
        events = gate_chat.as_events(reply)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(events)
        self.wfile.flush()
        self.close_connection = True

    def _forward(self, body: bytes) -> None:
        """Pass the request to the model's own server: events as they arrive, anything else whole."""
        upstream = http.client.HTTPConnection("127.0.0.1", self.model.spec.port, timeout=FORWARD_TIMEOUT)
        headers = {key: value for key, value in self.headers.items()
                   if key.lower() not in ("host", "connection", "content-length", "transfer-encoding")}
        try:
            upstream.request(self.command, self.path, body=body or None, headers=headers)
            reply = upstream.getresponse()
            events = reply.status < 300 and "text/event-stream" in (reply.getheader("Content-Type") or "")
            if events and self.command != "HEAD":
                self._begin(reply, ("Transfer-Encoding", "chunked"))
                return self._relay_events(reply)
            return self._relay_whole(reply)
        except (OSError, http.client.HTTPException) as exc:
            if self._answered:
                raise
            return self._no_answer(exc)
        finally:
            upstream.close()

    def _begin(self, reply: http.client.HTTPResponse, length: tuple[str, str]) -> None:
        """The status line and headers of the model's answer, with how long it is."""
        self._answered = True
        self.send_response(reply.status, reply.reason)
        for key, value in reply.getheaders():
            if key.lower() not in ("connection", "transfer-encoding", "content-length", "server", "date"):
                self.send_header(key, value)
        self.send_header(*length)
        self.end_headers()

    def _relay_whole(self, reply: http.client.HTTPResponse) -> None:
        """An answer that is not a stream: read it all, so a game can still be told before the status line."""
        data = reply.read()
        if self._card_taken():
            return self._card_busy()
        if reply.status >= 400 and gate_chat.context_too_long(data.decode("utf-8", "replace")):
            return self._too_long()
        empty = self.command == "HEAD" or reply.status in (204, 304)
        self._begin(reply, ("Content-Length", "0" if empty else str(len(data))))
        if not empty:
            self.wfile.write(data)

    def _chunk(self, data: bytes) -> None:
        if data:  # an empty chunk would end the body
            self.wfile.write(f"{len(data):X}\r\n".encode("ascii") + data + b"\r\n")
            self.wfile.flush()

    def _relay_events(self, reply: http.client.HTTPResponse) -> None:
        """Whole events as the model writes them; a game ends the answer with the sentence, cleanly."""
        pending = b""
        while True:
            try:
                data = reply.read1(65536)
            except (OSError, http.client.HTTPException):
                if not self._card_taken():
                    raise
                data = b""
            if self._card_taken():
                self._chunk(_last_words(card_busy_message()))
                self.close_connection = True
                break
            if not data:
                self._chunk(pending)
                break
            pending += data
            end = _whole_events(pending)
            self._chunk(pending[:end])
            pending = pending[end:]
        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()


class _GateServer(ThreadingHTTPServer):
    """The listener of one gated model: it knows which model every request belongs to."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], model: GateModel) -> None:
        super().__init__(address, _Handler)
        self.model = model


# --- running, starting, stopping ----------------------------------------------------------------------


def answers(port: int, name: str) -> bool:
    """Whether the gate of `name` answers on this port: another program there is not it."""
    if not preflight.listening(port):
        return False
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/health", timeout=2.0) as reply:
            health = json.loads(reply.read(100_000))
        return health.get("service") == SERVICE and health.get("model") == name
    except (OSError, ValueError, AttributeError):  # nexgen: allow reason="a port that does not say it is the gate is not serving it"
        return False


def _models_of(specs: list[ModelSpec]) -> list[GateModel]:
    """One `GateModel` per gated entry, each with the others as its siblings."""
    entries = gated(specs)
    return [
        GateModel(spec=spec, specs=specs, siblings=[other for other in entries if other.name != spec.name],
                  tools=McpTools(spec.gate.tools) if spec.gate and spec.gate.tools else None)
        for spec in entries
    ]


def serve(specs: list[ModelSpec], stop_event: threading.Event | None = None, say=print) -> int:
    """Run the gate in this process until `stop_event` says so (or forever); 0 when it ran, 1 when it could not."""
    entries = gated(specs)
    if not entries:
        say(t("No model declares a gate: add `gate: {port: 8090}` to one entry of the local-models file"))
        return 1
    models = _models_of(specs)
    servers: list[_GateServer] = []
    try:
        for model in models:
            assert model.spec.gate is not None
            try:
                servers.append(_GateServer(("127.0.0.1", model.spec.gate.port), model))
            except OSError as exc:
                raise GateError(t("{name}: the gate port {port} cannot be opened: {error}",
                                  name=model.spec.name, port=model.spec.gate.port, error=exc)) from exc
    except GateError as exc:
        for server in servers:
            server.server_close()
        say(str(exc))
        return 1
    gate_resume.sweep(entries)
    gate_resume.report_missing_setting(entries, say)
    threads = [threading.Thread(target=server.serve_forever, daemon=True) for server in servers]
    for thread in threads:
        thread.start()
    watcher = threading.Thread(target=gate_model.watch, args=(models, stop_event), daemon=True)
    watcher.start()
    _record_process(os.getpid())
    say(t("The gate serves {names}", names=", ".join(f"{m.spec.name} on {m.spec.gate.port}" for m in models if m.spec.gate)))
    try:
        if stop_event is None:
            threading.Event().wait()
        else:
            stop_event.wait()
    except KeyboardInterrupt:  # nexgen: allow reason="Ctrl+C is how a person stops the gate in a terminal"
        pass
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()
        for model in models:
            model.close()
        _forget_process()
    return 0


def status(specs: list[ModelSpec]) -> Outcome:
    """Read-only: whether the gate runs, and for each gated model its port, listener and model."""
    record = gate_record()
    running = model_process.is_ours(record)
    started = started_by_gate()
    rows = [{
        "name": spec.name,
        "gate_port": spec.gate.port if spec.gate else None,
        "listening": answers(spec.gate.port, spec.name) if spec.gate else False,
        "model_answering": model_slot.probe(spec),
        "started_by_gate": started.get(spec.name, ""),
        "idle_minutes": spec.gate.idle_minutes if spec.gate else None,
        "tools": [server.name for server in spec.gate.tools] if spec.gate else [],
    } for spec in specs]
    return Outcome(model_slot.EXIT_OK, {"ok": True, "running": running, "pid": record.get("pid") if running else None,
                                       "models": rows})


def stop(specs: list[ModelSpec]) -> Outcome:
    """Stop the gate and the models it started, and free their use."""
    record = gate_record()
    ended = model_process.kill_if_ours(int(record["pid"]), record) if record.get("pid") else False
    _forget_process()
    stopped: list[str] = []
    failed: list[str] = []
    for name in list(started_by_gate()):
        outcome = model_slot.stop_named(specs, name)
        if outcome.payload.get("ok"):
            stopped += outcome.payload.get("stopped") or []
            mark_stopped(name)
        else:
            failed.append(name)
    gate_resume.discard()  # with the gate down nothing would expire it
    if failed:
        return Outcome.failure(model_slot.EXIT_FAILED, "stop_failed",
                               t("These models are still running: {names}", names=", ".join(failed)), stopped=stopped)
    return Outcome(model_slot.EXIT_OK, {"ok": True, "gate_stopped": ended, "stopped": stopped})


def _spawn() -> subprocess.Popen:
    """Start the gate as a process of its own, no window, its output in the lane's log."""
    slot_state.directory().mkdir(parents=True, exist_ok=True)
    argv = [sys.executable, "-m", "nexgen_local", "gate", "run", "--service"]
    env = {**os.environ}
    root = str(Path(__file__).resolve().parents[1])  # the folder that holds nexgen_local and nexgen_core
    env["PYTHONPATH"] = root + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    with (slot_state.directory() / slot_state.GATE_LOG).open("ab") as log:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env, **detached_kwargs())


def start(specs: list[ModelSpec]) -> Outcome:
    """Start the gate hidden and wait until every gated port answers."""
    if not gated(specs):
        return Outcome.failure(model_slot.EXIT_INVALID, "no_gate",
                               t("No model declares a gate: add `gate: {port: 8090}` to one entry of the local-models file"))
    if gate_running():
        return Outcome(model_slot.EXIT_OK, {"ok": True, "already": True, "running": True,
                                           "pid": gate_record().get("pid")})
    proc = _spawn()
    _record_process(proc.pid)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if all(answers(spec.gate.port, spec.name) for spec in gated(specs) if spec.gate):
            return Outcome(model_slot.EXIT_OK, {"ok": True, "running": True, "pid": proc.pid})
        if proc.poll() is not None:
            break
        time.sleep(0.25)
    return Outcome.failure(model_slot.EXIT_FAILED, "gate_start_failed",
                           t("The gate did not answer in time: read {log}",
                             log=slot_state.directory() / slot_state.GATE_LOG),
                           pid=proc.pid)


def run(specs: list[ModelSpec], service: bool = False) -> int:
    """The `run` verb: lower the priority for the logon entry, then serve until stopped."""
    if service:
        lower_priority()
    return serve(specs)
