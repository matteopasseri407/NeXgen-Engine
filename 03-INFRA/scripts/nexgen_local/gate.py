"""The local model gate: the one address a client of a local model talks to.

One job: keep one local model up while it is wanted. A model whose entry declares a
`gate` is reached on the gate's port instead of its own; the first request starts it
(stopping the other gated model), each request resets its idle clock, and a watcher
stops it after `idle_minutes` without one. Before starting anything the gate asks the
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
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core import computer
from nexgen_core.processes import lower_priority, no_window_kwargs

from . import gate_chat, model_process, model_slot, preflight, slot_state, video_memory
from .gate_mcp import McpTools
from .model_slot import Outcome
from .models_config import DEFAULT_IDLE_MINUTES, ModelSpec

#: How often the watcher looks at the idle clocks.
IDLE_CHECK_SECONDS = 30
#: The files under the lane's state folder: the gate's own process, what it started, its log.
PROCESS_NAME = "gate-process.json"
STATE_NAME = "gate.json"
#: The Startup entry, its first line the mark that says the file is ours.
STARTUP_NAME = "NeXgen Local Gate.vbs"
STARTUP_MARK = "' NeXgen local gate: starts the local model gate hidden at logon"
#: A request to a model can take as long as a long generation.
FORWARD_TIMEOUT = 3600.0
#: What the gate answers when asked whether it is there.
SERVICE = "nexgen-local-gate"


class GateError(Exception):
    """The gate cannot do what was asked; the message is what a person reads."""


class CardBusy(GateError):
    """The card is busy with a game or another program: refuse now, never start a model behind it."""


def gated(specs: list[ModelSpec]) -> list[ModelSpec]:
    """The models this machine puts behind the gate, in declaration order."""
    return [spec for spec in specs if spec.gate]


# --- the state the gate keeps -------------------------------------------------------------------------


def started_by_gate() -> dict[str, str]:
    """Model -> when the gate started it; only these are ever stopped for being idle."""
    row = slot_state.read(STATE_NAME).get("started")
    return dict(row) if isinstance(row, dict) else {}


def mark_started(name: str) -> None:
    row = started_by_gate()
    row[name] = slot_state.now().isoformat(timespec="seconds")
    slot_state.write(STATE_NAME, {"started": row})


def mark_stopped(name: str) -> None:
    row = started_by_gate()
    if row.pop(name, None) is not None:
        slot_state.write(STATE_NAME, {"started": row})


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


# --- one gated model ---------------------------------------------------------------------------------


@dataclass
class GateModel:
    """One model behind the gate: its declaration, its clock and the lock a start takes."""

    spec: ModelSpec
    specs: list[ModelSpec]
    siblings: list[ModelSpec]
    tools: McpTools | None = None
    last_seen: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)
    #: Requests being served right now: a model in the middle of one is never idle.
    in_flight: int = 0
    serving: threading.Lock = field(default_factory=threading.Lock)

    @property
    def idle_minutes(self) -> int:
        return self.spec.gate.idle_minutes if self.spec.gate else DEFAULT_IDLE_MINUTES

    @property
    def runs_tools(self) -> bool:
        return bool(self.spec.gate and self.spec.gate.tools)

    def touch(self) -> None:
        """A request arrived: the idle clock starts again."""
        self.last_seen = time.monotonic()

    def begin(self) -> None:
        """A request starts: the idle clock restarts, and the watcher must not stop the model under it.

        A turn can run for minutes (a long generation, a slow tool server), and the watcher
        woke every half minute: with the clock reset only on arrival, it stopped a model that
        was answering, and the rest of that turn failed against a closed port.
        """
        with self.serving:
            self.in_flight += 1
        self.touch()

    def end(self) -> None:
        """A request ends, answered or not: from now on the idle clock runs again."""
        with self.serving:
            self.in_flight = max(0, self.in_flight - 1)
        self.touch()

    def serving_request(self) -> bool:
        with self.serving:
            return self.in_flight > 0

    def ensure_up(self) -> None:
        """Start this model if it is down, after stopping the other gated one; raise `GateError` if it cannot."""
        with self.lock:
            if model_slot.probe(self.spec):
                return
            game = video_memory.game_running(self.spec.game_processes) or (
                computer.person_state() == computer.PLAYING and "something full screen")
            if game:
                print(f"{self.spec.name}: not started, the video card is busy ({game} is running)", flush=True)
                raise CardBusy(t("The video card is busy: try again later"))
            for other in self.siblings:
                if model_slot.probe(other):
                    model_slot.stop_named(self.specs, other.name)
                    mark_stopped(other.name)
            # The sibling just stopped takes a moment to give its video memory back.
            reason = video_memory.wait_for_memory(self.spec.vram_gb or video_memory.DEFAULT_NEED_GB)
            if reason:
                print(f"{self.spec.name}: not started, the video card is busy ({reason})", flush=True)
                raise CardBusy(t("The video card is busy: try again later"))
            outcome = model_slot.use(self.specs, self.spec.name, self.idle_minutes, force=True)
            if not outcome.payload.get("ok"):
                raise GateError(str(outcome.payload.get("message") or t("{name} could not be started", name=self.spec.name)))
            mark_started(self.spec.name)
            self.touch()

    def stop_if_idle(self) -> bool:
        """Stop the model when the gate started it and nothing asked for it in time; True when it stopped."""
        if self.spec.name not in started_by_gate():
            return False
        if self.serving_request() or time.monotonic() - self.last_seen < self.idle_minutes * 60:
            return False
        with self.lock:
            if self.serving_request() or time.monotonic() - self.last_seen < self.idle_minutes * 60:
                return False
            outcome = model_slot.stop_named(self.specs, self.spec.name)
            if not outcome.payload.get("ok"):
                return False
            mark_stopped(self.spec.name)
            return True

    def close(self) -> None:
        if self.tools is not None:
            self.tools.close()


def _watch(models: list[GateModel], stop_event: threading.Event | None) -> None:
    """The idle watcher: one pass every `IDLE_CHECK_SECONDS` until the gate stops."""
    event = stop_event or threading.Event()
    while not event.wait(IDLE_CHECK_SECONDS):
        for model in models:
            try:
                model.stop_if_idle()
            except Exception as exc:  # nexgen: allow reason="a watcher pass that fails is written to the log and retried on the next one"
                print(t("idle check of {name} failed: {error}", name=model.spec.name, error=exc), flush=True)


# --- the HTTP side -----------------------------------------------------------------------------------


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
        try:
            self.model.ensure_up()
        except CardBusy as exc:
            return self._json(503, {"error": {"message": str(exc), "type": "card_busy", "code": "card_busy"}})
        except GateError as exc:
            return self._json(503, {"error": {"message": str(exc), "type": "gate_start_failed"}})
        if self.model.runs_tools and self.command == "POST" and path.endswith("/chat/completions"):
            return self._tool_chat(body)
        return self._forward(body)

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
            return self._json(502, {"error": {"message": t("the model did not answer: {error}", error=exc),
                                              "type": "upstream_error"}})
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
        """Pass the request to the model's own server and stream its answer back unchanged."""
        upstream = http.client.HTTPConnection("127.0.0.1", self.model.spec.port, timeout=FORWARD_TIMEOUT)
        headers = {key: value for key, value in self.headers.items()
                   if key.lower() not in ("host", "connection", "content-length", "transfer-encoding")}
        try:
            upstream.request(self.command, self.path, body=body or None, headers=headers)
            reply = upstream.getresponse()
        except (OSError, http.client.HTTPException) as exc:
            upstream.close()
            return self._json(502, {"error": {"message": t("the model did not answer: {error}", error=exc),
                                              "type": "upstream_error"}})
        try:
            if reply.status >= 400:
                detail = reply.read(1_000_000)
                if gate_chat.context_too_long(detail.decode("utf-8", "replace")):
                    return self._too_long()
            self.send_response(reply.status, reply.reason)
            for key, value in reply.getheaders():
                if key.lower() not in ("connection", "transfer-encoding", "content-length", "server", "date"):
                    self.send_header(key, value)
            if self.command == "HEAD" or reply.status in (204, 304):
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if reply.status >= 400:
                self.send_header("Content-Length", str(len(detail)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(detail)
                return
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            while True:
                chunk = reply.read(65536)
                if not chunk:
                    break
                self.wfile.write(f"{len(chunk):X}\r\n".encode("ascii") + chunk + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        finally:
            upstream.close()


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
    threads = [threading.Thread(target=server.serve_forever, daemon=True) for server in servers]
    for thread in threads:
        thread.start()
    watcher = threading.Thread(target=_watch, args=(models, stop_event), daemon=True)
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
    if failed:
        return Outcome.failure(model_slot.EXIT_FAILED, "stop_failed",
                               t("These models are still running: {names}", names=", ".join(failed)), stopped=stopped)
    return Outcome(model_slot.EXIT_OK, {"ok": True, "gate_stopped": ended, "stopped": stopped})


def _spawn() -> subprocess.Popen:
    """Start the gate as a process of its own, no window, its output in the lane's log."""
    slot_state.directory().mkdir(parents=True, exist_ok=True)
    argv = [sys.executable, "-m", "nexgen_local", "gate", "run", "--service"]
    kwargs = no_window_kwargs()
    if os.name == "nt":
        kwargs["creationflags"] = (kwargs.get("creationflags", 0)
                                   | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS)
    else:
        kwargs["start_new_session"] = True
    env = {**os.environ}
    root = str(Path(__file__).resolve().parents[1])  # the folder that holds nexgen_local and nexgen_core
    env["PYTHONPATH"] = root + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    with (slot_state.directory() / slot_state.GATE_LOG).open("ab") as log:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env, **kwargs)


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
