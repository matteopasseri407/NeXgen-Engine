"""A throwaway machine with a pretend `llama-server` and a pretend `strata`, for the local-model tests.

The pretend programs are real programs on disk (a batch file on Windows, a script elsewhere) that open a
local port and answer what the real ones answer to the engine's questions. Nothing real is started.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import time
import urllib.request
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_local import cli, video_memory  # noqa: E402

SERVER = '''
import http.server, json, sys, threading
def arg(name, default=""):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default
KIND, ALIAS = arg("--kind", "llama"), arg("--alias")
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/quit":
            self.send_response(200); self.end_headers()
            threading.Thread(target=self.server.shutdown).start(); return
        body = {"data": [{"id": ALIAS, "owned_by": "llamacpp"}]}
        if self.path == "/health":
            body = {"status": "ok"} if KIND == "llama" else {"status": "ok", "service": "strata", "model": ALIAS}
        self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(body).encode())
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", int(arg("--port"))), H).serve_forever()
'''
#: `strata runtime start|stop --profile P`: start leaves a background server and returns, as the real one does.
STRATA = '''
import json, os, subprocess, sys, time, urllib.request
from pathlib import Path
here = Path(__file__).parent
action, profile = sys.argv[2], sys.argv[4]
port, model = json.loads((here / f"{profile}.json").read_text())
with open(here / "strata-calls.txt", "a") as calls:
    calls.write(" ".join(sys.argv[1:]) + chr(10))
if action == "start":
    flags = {"creationflags": 0x08000200} if os.name == "nt" else {"start_new_session": True}
    subprocess.Popen([sys.executable, str(here / "server.py"), "--kind", "strata", "--port", str(port),
                      "--alias", model], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **flags)
    time.sleep(0.3)
else:
    urllib.request.urlopen(f"http://127.0.0.1:{port}/quit", timeout=5).read()
'''
CRASH_OOM = 'import sys; print("ggml_vulkan: failed to allocate buffer: out of memory"); sys.exit(1)'


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def answers(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as reply:
            return reply.status == 200
    except OSError:
        return False


class Box:
    """Its home, its declaration file, a model file and the pretend programs."""

    def __init__(self, tmp_path: Path, monkeypatch) -> None:
        self.tmp = tmp_path
        self.home = tmp_path / "home"
        self.home.mkdir()
        self.file = tmp_path / "local-models.yaml"
        monkeypatch.setenv("NEXGEN_HOME", str(self.home))
        monkeypatch.setenv("NEXGEN_LOCAL_MODELS", str(self.file))
        # No test asks the real card: a machine with or without one must behave the same.
        monkeypatch.setattr(video_memory, "_detected", lambda: None)
        (tmp_path / "server.py").write_text(SERVER, encoding="utf-8")
        (tmp_path / "strata.py").write_text(STRATA, encoding="utf-8")
        (tmp_path / "oom.py").write_text(CRASH_OOM, encoding="utf-8")
        self.llama = self.program("llama-server", "server.py")
        self.strata = self.program("strata", "strata.py")
        self.gguf = tmp_path / "tiny.gguf"
        self.gguf.write_bytes(b"GGUF")
        self.ports: set[int] = set()

    def program(self, name: str, script: str) -> str:
        """A program on disk that runs `script` with the same arguments."""
        if os.name == "nt":
            path = self.tmp / f"{name}.cmd"
            path.write_text(f'@echo off\n"{sys.executable}" "{self.tmp / script}" %*\n', encoding="utf-8")
        else:
            path = self.tmp / name
            path.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{self.tmp / script}" "$@"\n', encoding="utf-8")
            path.chmod(0o755)
        return path.as_posix()

    def port(self) -> int:
        port = free_port()
        self.ports.add(port)
        return port

    def llama_row(self, name: str, port: int | None = None, **more) -> dict:
        return {"name": name, "engine": "llama.cpp", "program": self.llama, "model": self.gguf.as_posix(),
                "port": port or self.port(), **more}

    def strata_row(self, name: str, profile: str, served: str, **more) -> dict:
        port = self.port()
        (self.tmp / f"{profile}.json").write_text(json.dumps([port, served]), encoding="utf-8")
        return {"name": name, "engine": "strata", "program": self.strata, "profile": profile, "model": served,
                "port": port, "start_timeout_seconds": 30, **more}

    def declare(self, *rows: dict, **top) -> None:
        # JSON is YAML: the declaration the engine reads, without quoting rules to get wrong here.
        self.file.write_text(json.dumps({**top, "models": list(rows)}), encoding="utf-8")

    def run(self, capsys, *argv: str) -> tuple[int, dict]:
        capsys.readouterr()
        code = cli.main([*argv, "--json"])
        return code, json.loads(capsys.readouterr().out)

    def close(self) -> None:
        try:
            cli.main(["stop", "--json"])
        except SystemExit:
            pass
        for port in self.ports:
            if answers(port):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/quit", timeout=2).read()
                except OSError:
                    pass
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and any(answers(port) for port in self.ports):
            time.sleep(0.1)
