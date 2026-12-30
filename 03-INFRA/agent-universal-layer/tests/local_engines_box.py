"""A throwaway machine with a pretend `llama-server`, `strata` and `unsloth`, for the local-model tests.

The pretend programs are real programs on disk (a batch file on Windows, a script elsewhere) that open a
local port and answer what the real ones answer to the engine's questions. Strata's saved profile and
Unsloth's database are pretend too, in the places those programs' own variables name. Nothing real is started.
"""
from __future__ import annotations

import json
import os
import socket
import sqlite3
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
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(200); self.end_headers(); self.wfile.write(json.dumps({"model": ALIAS}).encode())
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
#: `unsloth studio --api-only --port N`: health for anyone, status, load and unload only with the key.
UNSLOTH = '''
import http.server, json, sys, threading
from pathlib import Path
here = Path(__file__).parent
port = int(sys.argv[sys.argv.index("--port") + 1])
loaded = {}
class H(http.server.BaseHTTPRequestHandler):
    def reply(self, body, code=200):
        self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(body).encode())
    def known(self):
        return self.headers.get("Authorization") == "Bearer pretend-key"
    def do_GET(self):
        if self.path == "/quit":
            self.reply({}); threading.Thread(target=self.server.shutdown).start(); return
        if self.path in ("/health", "/api/health"):
            return self.reply({"status": "healthy", "service": "Unsloth UI Backend"})
        if not self.known():
            return self.reply({"detail": "no key"}, 401)
        self.reply({"model_identifier": loaded.get("model_path"), "gguf_variant": loaded.get("gguf_variant")})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self.known():
            return self.reply({"detail": "no key"}, 401)
        with open(here / "unsloth-calls.txt", "a") as calls:
            calls.write(self.path + " " + json.dumps(body, sort_keys=True) + chr(10))
        loaded.clear()
        if self.path.endswith("/load"):
            loaded.update(body)
        self.reply({"status": "ok"})
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", port), H).serve_forever()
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
        (tmp_path / "unsloth.py").write_text(UNSLOTH, encoding="utf-8")
        monkeypatch.setenv("STRATA_PROFILE_DIR", str(tmp_path / "strata-profiles"))
        monkeypatch.setenv("UNSLOTH_STUDIO_HOME", str(tmp_path / "studio"))
        monkeypatch.setenv("UNSLOTH_API_KEY", "pretend-key")
        self.unsloth = self.program("unsloth", "unsloth.py")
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

    def strata_source(self, profile: str, port: int, served: str, ctx: int = 262144) -> Path:
        """What Strata keeps: a saved profile naming the run config it serves."""
        run = self.tmp / f"run-{profile}.json"
        run.write_text(json.dumps({"args": ["--max-context", str(ctx), "--kv", "int8"], "port": port,
                                   "model_name": served, "api_key": "never-shown"}), encoding="utf-8")
        profiles = self.tmp / "strata-profiles"
        profiles.mkdir(exist_ok=True)
        (profiles / f"{profile}.json").write_text(
            json.dumps({"schema_version": 1, "id": profile, "source_config": str(run), "overrides": {}}), encoding="utf-8")
        return run

    def unsloth_source(self, rows: dict, chat: dict | None = None) -> Path:
        """What Unsloth Studio keeps: the saved run settings of each model, in its database."""
        database = self.tmp / "studio" / "studio.db"
        database.parent.mkdir(exist_ok=True)
        connection = sqlite3.connect(database)
        connection.execute("CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value_json TEXT)")
        connection.execute("INSERT OR REPLACE INTO app_settings VALUES (?, ?)",
                           ("openai_api_auto_switch_overrides", json.dumps(rows)))
        connection.execute("CREATE TABLE IF NOT EXISTS chat_settings (key TEXT PRIMARY KEY, value_json TEXT)")
        for key, value in (chat or {}).items():
            connection.execute("INSERT OR REPLACE INTO chat_settings VALUES (?, ?)", (key, json.dumps(value)))
        connection.commit()
        connection.close()
        return database

    def unsloth_row(self, name: str, model: str = "Org/Model-GGUF:Q4_K_M", ctx: int = 131000, **more) -> dict:
        self.unsloth_source({model: {"custom_context_length": ctx, "kv_cache_dtype": "q8_0"}})
        return {"name": name, "engine": "unsloth", "program": self.unsloth, "model": model,
                "port": self.port(), "start_timeout_seconds": 30, **more}

    def strata_row(self, name: str, profile: str, served: str, **more) -> dict:
        port = self.port()
        (self.tmp / f"{profile}.json").write_text(json.dumps([port, served]), encoding="utf-8")
        self.strata_source(profile, port, served)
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
