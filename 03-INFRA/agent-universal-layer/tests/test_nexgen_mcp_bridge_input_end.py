"""The HTTP bridge ends when its input does, whatever its child and its server are doing.

The real bridge, started hidden, in front of a server of the test's own that holds its event stream
open for ever. The stand-in for npm behaves like the real child: it stays alive, keeps a connection
open through the bridge, never reads the end of its own input and does not leave when asked.
Every process shares the bridge's output, so that output ending proves none of them is left.
"""
from __future__ import annotations

import http.server
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest
from nexgen_core.processes import no_window_kwargs

BRIDGE = Path(__file__).resolve().parents[1] / "mcp" / "mcp-http-bridge.mjs"
NODE = shutil.which("node") or "node"
PIN = "mcp-remote@0.1.38"
#: The bridge's own grace steps add up to a few seconds; this is far past them.
LIMIT = 15
FAKE_NPM = r"""
const http = require('node:http');
const fs = require('node:fs');
fs.writeFileSync(process.env.FAKE_STARTED, 'started');
for (const signal of ['SIGTERM', 'SIGHUP', 'SIGINT']) process.on(signal, () => {});
setTimeout(() => {}, 60000);
const url = process.argv[process.argv.indexOf('mcp-remote') + 1];
http.get(url, (answer) => { answer.on('data', () => {}); answer.on('error', () => {}); process.stdout.write('ready\n'); })
  .on('error', () => {});
"""


class _Stream(http.server.BaseHTTPRequestHandler):
    """An event stream that sends one event and then stays open until the test is over."""

    done = threading.Event()

    def do_GET(self):  # noqa: N802 - the name the base class calls
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        self.wfile.write(b"data: hello\n\n")
        self.wfile.flush()
        self.done.wait(60)

    def log_message(self, *args):
        pass


@pytest.fixture
def bridge(tmp_path: Path):
    """What starts a bridge: its command, its environment and the mark the child leaves when it starts."""
    _Stream.done = threading.Event()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Stream)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fake = tmp_path / "fake-npm-cli.js"
    fake.write_text(FAKE_NPM, encoding="utf-8")
    env = {**os.environ, "npm_execpath": str(fake), "FAKE_BRIDGE_TOKEN": "not-a-secret",
           "FAKE_STARTED": str(tmp_path / "started")}
    command = [NODE, str(BRIDGE), f"http://127.0.0.1:{server.server_address[1]}/mcp", "FAKE_BRIDGE_TOKEN", PIN]
    started: list[subprocess.Popen] = []

    def start(stdin=subprocess.PIPE) -> subprocess.Popen:
        process = subprocess.Popen(command, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   env=env, **no_window_kwargs())
        started.append(process)
        return process

    start.command, start.env, start.mark = command, env, tmp_path / "started"
    yield start
    _Stream.done.set()
    for process in started:
        process.kill()
    server.shutdown()
    server.server_close()


def _ends(process: subprocess.Popen) -> int:
    """Waits for the bridge and for everything that holds its output; fails past the limit."""
    process.communicate(timeout=LIMIT)
    return process.returncode


def test_what_the_client_writes_reaches_the_child(bridge, tmp_path):
    (tmp_path / "fake-npm-cli.js").write_text(
        "process.stdin.once('data', (chunk) => process.stdout.write(chunk));", encoding="utf-8")
    process = bridge()
    process.stdin.write(b"a message\n")
    process.stdin.flush()
    assert process.stdout.readline().strip() == b"a message"


def test_the_input_closing_while_the_child_holds_a_connection(bridge):
    process = bridge()
    assert process.stdout.readline().strip() == b"ready"
    time.sleep(1)
    assert _ends(process) == 0


def test_the_input_closing_while_the_child_is_still_starting(bridge):
    process = bridge()
    deadline = time.monotonic() + LIMIT
    while not bridge.mark.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert _ends(process) == 0


@pytest.mark.parametrize("empty", ["devnull", "closed-pipe"])
def test_an_input_already_over_at_the_start(bridge, empty):
    if empty == "devnull":
        process = bridge(stdin=subprocess.DEVNULL)
    else:
        read, write = os.pipe()
        os.close(write)
        process = bridge(stdin=read)
        os.close(read)
    assert _ends(process) == 0


def test_a_node_client_that_ends_the_input(bridge, tmp_path):
    client = tmp_path / "client.js"
    client.write_text(
        "const { spawn } = require('node:child_process');\n"
        "const [command, ...args] = process.argv.slice(2);\n"
        "const bridge = spawn(command, args, { stdio: ['pipe', 'pipe', 'ignore'], windowsHide: true });\n"
        "bridge.stdout.once('data', () => bridge.stdin.end());\n"
        "bridge.stdout.on('data', () => {});\n"
        f"const late = setTimeout(() => {{ bridge.kill('SIGKILL'); process.exit(3); }}, {LIMIT * 1000});\n"
        "bridge.on('exit', (code) => { clearTimeout(late); process.exit(code ?? 2); });\n",
        encoding="utf-8")
    done = subprocess.run([NODE, str(client), *bridge.command], env=bridge.env, capture_output=True,
                          timeout=LIMIT * 2, check=False, **no_window_kwargs())
    assert done.returncode == 0
