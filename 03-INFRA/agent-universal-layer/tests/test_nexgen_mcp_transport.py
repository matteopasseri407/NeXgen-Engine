"""Real local peers exercise reply correlation, deadlines and pipe cleanup."""
from __future__ import annotations

import importlib.util
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

# These tests launch and reap real subprocesses with millisecond deadlines: run
# concurrently with the rest of the suite they lose their race to machine load
# (verified 2026-10-17: 6 failures under `-n auto`, all green serially). The pin
# keeps every test - it only stops this module from competing with itself, not
# from sharing the machine with fifteen other workers, so every wait below is
# derived from the deadline the test declares instead of being a fixed number.
pytestmark = pytest.mark.xdist_group("serial")

#: What the declared deadline does not cover: starting a fresh peer. Measured here
#: during `-n auto`, a bare `python -u -c pass` costs 0.25s on 16 loaded workers,
#: and `_exchange`'s own contract leaves provisioning outside the deadline ("this
#: deadline starts with RPC I/O"). The rest of the budget is a margin on the
#: deadline itself. Kept below the 30s the silent peers sleep, so a transport that
#: ignores its deadline still fails this module instead of waiting forever.
PEER_START_SECONDS = 10.0
DEADLINE_MARGIN = 5.0


def _declared_deadline(handle, method: str) -> float:
    """The deadline the call declares, in seconds: `startup` for anything but a tool call."""
    key = "tool" if method == "tools/call" else "startup"
    return float((handle.spec.get("timeouts") or {})[key])


def _budget(handle, method: str) -> float:
    """How long one call here may take before the transport is called hung."""
    return PEER_START_SECONDS + _declared_deadline(handle, method) * DEADLINE_MARGIN


@pytest.fixture(scope="module")
def proxy():
    path = Path(__file__).resolve().parents[1] / "mcp" / "lazy-mcp.py"
    spec = importlib.util.spec_from_file_location("mcp_transport_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _stdio(proxy, code, **spec):
    return proxy._ServerHandle("synthetic", {
        "command": sys.executable, "args": ["-u", "-c", code],
        "timeouts": {"startup": 0.15, "tool": 0.15}, **spec,
    })


def _bounded_call(handle, method="tools/call", params=None):
    """One RPC, waited for with `_budget`: the peer to start, the deadline, its margin.

    What the call proves is that the transport answers inside the deadline it
    declares - a bounded reply, the peer reaped - never that a machine running the
    whole suite in parallel gets there within a fixed 1.5s. A peer that answers
    late on a loaded machine is the same result as one that never answers, which
    is how a deadline held on an idle machine failed on a busy one.
    """
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(handle.rpc, method, params or {}, 42)
    try:
        try:
            return future.result(timeout=_budget(handle, method))
        except TimeoutError:
            pytest.fail("RPC exceeded its declared deadline while the peer stayed alive")
    finally:
        handle.stop()
        if handle.proc:
            handle.proc.wait(timeout=_budget(handle, method))
        pool.shutdown(wait=True)


def test_stdio_ignores_notifications_and_other_request_ids(proxy):
    handle = _stdio(proxy, '''
import json, sys
for line in sys.stdin:
    req = json.loads(line)
    for frame in [
        {"jsonrpc": "2.0", "method": "notifications/message", "params": {}},
        {"jsonrpc": "2.0", "id": req["id"] + 1, "result": {"stale": True}},
        {"jsonrpc": "2.0", "id": req["id"], "result": {"text": "città"}},
    ]:
        print(json.dumps(frame), flush=True)
''', timeouts={"tool": 1})
    assert _bounded_call(handle)["result"] == {"text": "città"}


@pytest.mark.parametrize("method", ["tools/call", "tools/list"])
def test_stdio_silent_peer_obeys_declared_deadline_and_is_reaped(proxy, method):
    handle = _stdio(proxy, "import sys\nfor line in sys.stdin: pass")
    response = _bounded_call(handle, method)
    assert "timeout" in response["error"]["message"].lower()
    assert handle.proc.returncode is not None


def test_stdio_blocked_input_write_obeys_deadline(proxy):
    handle = _stdio(proxy, "import time; time.sleep(30)")
    response = _bounded_call(handle, params={"text": "x" * 2_000_000})
    assert "timeout" in response["error"]["message"].lower()


def test_stdio_partial_frame_obeys_deadline(proxy):
    handle = _stdio(proxy, '''
import sys, time
sys.stdin.readline()
sys.stdout.write('{"jsonrpc": "2.0", "id": 42, "result": ')
sys.stdout.flush()
time.sleep(30)
''')
    assert "timeout" in _bounded_call(handle)["error"]["message"].lower()


def test_stdio_invalid_reply_does_not_echo_provider_payload(proxy):
    secret = "sk-" + "syntheticcredential" * 3
    handle = _stdio(proxy, f"import sys\nfor line in sys.stdin: print({secret!r}, flush=True)")
    response = _bounded_call(handle)
    assert "error" in response
    assert secret not in json.dumps(response)


def test_stdio_reply_size_is_bounded(proxy, monkeypatch):
    """A reply over the limit is refused, not truncated or streamed through.

    The deadline here is seconds, not milliseconds: this peer has to answer for the
    test to see anything at all, and what is bounded is the size of the reply, not
    the time it takes. At 0.15s a loaded machine answered "RPC timeout" instead
    (`-n auto`, 2026-10-18), which is a fact about the machine, not about the limit.
    """
    monkeypatch.setattr(proxy, "MAX_REPLY_BYTES", 4096, raising=False)
    handle = _stdio(proxy, '''
import sys, json
for line in sys.stdin:
    req = json.loads(line)
    print(json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": {"text": "x" * 9000}}), flush=True)
''', timeouts={"startup": 2, "tool": 2})
    response = _bounded_call(handle)
    assert "error" in response
    assert "limit" in response["error"]["message"].lower()


def test_modern_only_stdio_negotiation_is_retained_for_tool_calls(proxy):
    handle = _stdio(proxy, '''
import sys, json
for line in sys.stdin:
    req = json.loads(line)
    if "id" not in req:
        continue
    meta = req.get("params", {}).get("_meta", {})
    modern = meta.get("io.modelcontextprotocol/protocolVersion") == "2026-07-28"
    result = {"tools": []} if req["method"] == "tools/list" else {"ok": True}
    frame = {"jsonrpc": "2.0", "id": req["id"]}
    frame.update({"result": result} if modern else {"error": {"code": -32022, "message": "modern envelope required"}})
    print(json.dumps(frame), flush=True)
''', timeouts={"startup": 1, "tool": 1})
    try:
        assert handle.tools_list() == []
        response = handle.rpc("tools/call", {}, 42)
        assert response.get("result") == {"ok": True}, response
    finally:
        handle.stop()


def test_stdio_timeout_stops_descendant_server(proxy):
    """When the tool deadline expires the descendant goes with the server.

    Only the tool deadline is meant to expire: 0.2 s is a property of the
    transport, not a measurement of this machine, because the fake server
    never answers that call. Learning the descendant's port is a fresh peer
    starting instead, so it gets the module's own start budget: sharing the
    tool deadline (1 s) made a loaded machine lose the race to `python -u`,
    and the KeyError on the missing result said nothing about the timeout
    this test exists to prove.
    """
    code = '''
import sys, json, subprocess
child = subprocess.Popen([sys.executable, "-u", "-c", "import socket, time; s=socket.socket(); s.bind(('127.0.0.1',0)); s.listen(); print(s.getsockname()[1], flush=True); time.sleep(30)"], stdout=subprocess.PIPE, text=True)
port = int(child.stdout.readline())
for line in sys.stdin:
    req = json.loads(line)
    if req["id"] == 41:
        print(json.dumps({"jsonrpc": "2.0", "id": 41, "result": {"port": port}}), flush=True)
'''
    handle = _stdio(proxy, code, timeouts={"startup": PEER_START_SECONDS, "tool": 0.2})
    try:
        answer = handle.rpc("tools/list", {}, 41)
        assert "result" in answer, answer
        port = answer["result"]["port"]
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass
        response = _bounded_call(handle)
        assert "timeout" in response["error"]["message"].lower()
        with socket.socket() as probe:
            probe.settimeout(0.5)
            assert probe.connect_ex(("127.0.0.1", port)) != 0
    finally:
        handle.stop()


def test_tool_without_optional_description_does_not_break_index(proxy, monkeypatch):
    waiter = proxy.Waiter()
    handle = proxy._ServerHandle("synthetic", {})
    handle.index = [{"name": "read_value", "inputSchema": {"type": "object"}}]
    handle.index_at = time.time()
    monkeypatch.setattr(proxy, "_lazy_servers", lambda: {"synthetic": {}})
    monkeypatch.setattr(waiter, "_handle", lambda *_: handle)
    entry = waiter.index()["servers"]["synthetic"]["tools"][0]
    assert entry == {"name": "read_value", "hint": ""}
    waiter.shutdown()


@pytest.mark.parametrize("timeout", [None, False, 0, -1, "nan", "inf", {}])
def test_invalid_deadline_is_refused_before_process_start(proxy, timeout):
    handle = _stdio(proxy, "raise SystemExit(42)", timeouts={"tool": timeout})
    assert "timeout" in handle.rpc("tools/call", {}, 42)["error"]["message"].lower()
    assert handle.proc is None


@pytest.fixture
def http_peer():
    stopped = threading.Event()
    mode = {"value": "sse"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            if mode["value"] in ("json", "wrong_id"):
                body = json.dumps({"jsonrpc": "2.0", "id": req["id"] + (mode["value"] == "wrong_id"), "result": {"text": "città"}}, ensure_ascii=False).encode()
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.wfile.flush()
                return
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            if mode["value"] == "sse":
                for frame in [
                    {"jsonrpc": "2.0", "method": "notifications/message", "params": {}},
                    {"jsonrpc": "2.0", "id": req["id"] + 1, "result": {"stale": True}},
                    {"jsonrpc": "2.0", "id": req["id"], "result": {"ok": True}},
                ]:
                    self.wfile.write(("data: " + json.dumps(frame) + "\n\n").encode())
                    self.wfile.flush()
            elif mode["value"] == "drip":
                while not stopped.wait(0.02):
                    try:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
                    except OSError:
                        break
            stopped.wait(3)
            self.close_connection = True

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
    worker.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/mcp", mode
    finally:
        stopped.set()
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_http_sse_matches_reply_before_connection_closes(proxy, http_peer):
    url, _ = http_peer
    handle = proxy._ServerHandle("synthetic", {"url": url, "timeouts": {"tool": 0.5}})
    started = time.monotonic()
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(handle.rpc, "tools/call", {}, 42)
    try:
        response = future.result(timeout=1.5)
        assert response["id"] == 42
        assert response["result"] == {"ok": True}
        assert time.monotonic() - started < 1.5
    finally:
        # The fixture closes the connection; do not wait forever on old code.
        pool.shutdown(wait=False)


@pytest.mark.parametrize("mode", ["json", "wrong_id"])
def test_http_json_reply_id_and_utf8(proxy, http_peer, mode):
    url, peer_mode = http_peer
    peer_mode["value"] = mode
    handle = proxy._ServerHandle("synthetic", {"url": url, "timeouts": {"tool": 1}})
    response = handle.rpc("tools/call", {}, 42)
    if mode == "json":
        assert response["result"] == {"text": "città"}
    else:
        assert "error" in response
        assert "ID" in response["error"]["message"]


@pytest.mark.parametrize("mode", ["silent", "drip"])
def test_http_live_connection_cannot_extend_declared_deadline(proxy, http_peer, mode):
    url, peer_mode = http_peer
    peer_mode["value"] = mode
    handle = proxy._ServerHandle("synthetic", {"url": url, "timeouts": {"tool": 0.15}})
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(handle.rpc, "tools/call", {}, 42)
    try:
        response = future.result(timeout=1.5)
        assert "timeout" in response["error"]["message"].lower()
    finally:
        pool.shutdown(wait=False)


@pytest.mark.skipif(os.name != "posix", reason="POSIX signal delivery; Windows tree cleanup tested separately")
@pytest.mark.parametrize("interruption", [signal.SIGTERM, signal.SIGINT])
def test_waiter_signal_cleans_up_owned_server(tmp_path, interruption):
    code = '''
import sys, json, socket, os, time
s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen()
for line in sys.stdin:
    req = json.loads(line)
    print(json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": {"content": [{"type": "text", "text": json.dumps({"pid": os.getpid(), "port": s.getsockname()[1]})}]}}), flush=True)
time.sleep(30)  # peers may keep serving after their stdin closes
'''
    manifest_dir = tmp_path / "03-INFRA/agent-universal-layer/mcp"
    manifest_dir.mkdir(parents=True)
    (manifest_dir / "manifest.yaml").write_text(json.dumps({"servers": {"synthetic": {
        "lazy": True, "readonly": True, "command": sys.executable, "args": ["-u", "-c", code],
        "timeouts": {"tool": 1},
    }}}))
    source = Path(__file__).resolve().parents[1] / "mcp/lazy-mcp.py"
    proc = subprocess.Popen([sys.executable, str(source)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                            start_new_session=True,
                            env={**os.environ, "AGENT_VAULT_DATA": str(tmp_path), "LAZY_MCP_LOG": str(tmp_path / "audit.jsonl")})
    child = None
    try:
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "lazy_call", "arguments": {"server": "synthetic", "tool": "read", "arguments": {}},
        }}
        proc.stdin.write(json.dumps(request) + "\n")
        proc.stdin.flush()
        with ThreadPoolExecutor(max_workers=1) as pool:
            response = json.loads(pool.submit(proc.stdout.readline).result(timeout=15))
        child = json.loads(response["result"]["content"][0]["text"])
        proc.send_signal(interruption)
        proc.wait(timeout=20)
        with socket.socket() as probe:
            probe.settimeout(0.5)
            assert probe.connect_ex(("127.0.0.1", child["port"])) != 0, "server survived waiter termination"
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=10)
        if child is not None:
            with socket.socket() as probe:
                probe.settimeout(0.2)
                if probe.connect_ex(("127.0.0.1", child["port"])) == 0:
                    try:
                        os.killpg(child["pid"], signal.SIGKILL)
                    except ProcessLookupError:
                        pass


def test_http_requests_carry_the_engine_user_agent(proxy, monkeypatch):
    """`mcp.brevo.com` answers 403 to `Python-urllib/3.x`: every HTTP call names itself.

    A real remote server reads the header before the body, so a fake `urlopen` is
    enough to prove what the handle sends on the one request it builds.
    """
    import lazy_server_handle as handles

    seen = []

    class _Reply:
        headers = {"Content-Type": "application/json"}

        def __init__(self) -> None:
            self.body = json.dumps({"jsonrpc": "2.0", "id": 42, "result": {}}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def read1(self, _size: int) -> bytes:
            chunk, self.body = self.body, b""
            return chunk

    def fake_urlopen(request, timeout=None):
        seen.append(request)
        return _Reply()

    monkeypatch.setattr(handles.urllib.request, "urlopen", fake_urlopen)
    handle = handles.ServerHandle(
        "synthetic",
        {"url": "https://mcp.invalid/mcp", "timeouts": {"tool": 1}},
        provisioning=lambda: {},
        credentials=object(),
        process_helpers=lambda: (None, None, lambda: {}),
        reply_limit=lambda: handles.MAX_REPLY_BYTES,
        client_info={"name": "test", "version": "1"},
    )

    assert handle.rpc("tools/call", {}, 42)["result"] == {}
    assert seen[0].get_header("User-agent") == "nexgen-lazy-mcp"

