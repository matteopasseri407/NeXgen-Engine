"""A connector that answers but refuses the key is not "reachable": the doctor says which it is."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from nexgen_core import deposit_env, i18n
from nexgen_core.checks.reachability_checks import check_mcp_reachability
from nexgen_core.report import Severity

GOOD = "good-key-value"


class _Notes(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(200 if self.headers.get("Authorization") == f"Bearer {GOOD}" else 401)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Notes)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/mcp"
    httpd.shutdown()
    httpd.server_close()


def _doctor(tmp_path, monkeypatch, url: str, key: str):
    home, vault = tmp_path / "home", tmp_path / "vault"
    mcp = vault / "03-INFRA" / "agent-universal-layer" / "mcp"
    mcp.mkdir(parents=True)
    home.mkdir()
    (mcp / "manifest.yaml").write_text(json.dumps({"schema_version": 1, "servers": {"notes": {
        "transport": "http", "tier": "core", "url": url, "auth": {"type": "bearer", "env": "NOTES_TOKEN"},
        "targets": ["claude"]}}}), encoding="utf-8")
    for name in ("HOME", "USERPROFILE", "NEXGEN_HOME"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("NEXGEN_SECRETS_ENV", str(tmp_path / "secrets.env"))
    monkeypatch.setenv("NOTES_TOKEN", key)
    monkeypatch.setattr(deposit_env, "_CACHE", ((), {}))
    i18n.set_language("en")
    found = {o.id: o for o in check_mcp_reachability(vault, home, timeout=5)}
    return found["mcp.reachable.notes"]


def test_a_refused_key_is_broken_and_says_how_to_replace_it_without_showing_it(tmp_path, monkeypatch, server):
    outcome = _doctor(tmp_path, monkeypatch, server, "revoked-key-value")

    assert outcome.severity == Severity.BROKEN and "refuses this computer's key (HTTP 401)" in outcome.message
    assert outcome.action.endswith("nexgen secret set NOTES_TOKEN")
    assert "revoked-key-value" not in outcome.message + outcome.action


def test_an_accepted_key_is_fine(tmp_path, monkeypatch, server):
    outcome = _doctor(tmp_path, monkeypatch, server, GOOD)

    assert outcome.severity == Severity.OK and "the key is accepted" in outcome.message
