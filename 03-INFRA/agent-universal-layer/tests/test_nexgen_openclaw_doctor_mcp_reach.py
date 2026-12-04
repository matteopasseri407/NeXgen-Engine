"""The doctor probes every mounted HTTP MCP server and blames a 404 on the URL.

A connector left on `/mcp` instead of the published `/mcp-<token>` answers 404
on every call, and nothing used to notice. The check sends the same `initialize`
the client would, with the bearer the gateway's environment resolves, and reads
the answer: 404 is a failure, silence is a warning, a 2xx is a pass. The client
is handed in, so no test opens a socket, and no line ever carries the token or
the path after `/mcp-`.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402 - sys.path shim
from nexgen_core.openclaw.doctor_mcp_reach import CHECK_ID, check_mcp_urls  # noqa: E402 - sys.path shim
from nexgen_core.report import Severity  # noqa: E402 - sys.path shim

SECRET_PATH = "a1b2c3d4"
SECRET_TOKEN = "token-che-non-deve-comparire"
URL = f"http://127.0.0.1:8081/mcp-{SECRET_PATH}"

#: The mounted shape from the gateway: the engine routes a secret URL through its stdio bridge.
BRIDGED = {"mcp": {"servers": {"vault-library": {
    "command": "node",
    "args": ["/opt/nexgen/mcp-http-bridge.mjs", "${VAULT_LIBRARY_URL}", "VAULT_LIBRARY_TOKEN", "mcp-remote@0.1.38"],
}}}}
ENV = {"VAULT_LIBRARY_URL": URL, "VAULT_LIBRARY_TOKEN": SECRET_TOKEN}


@pytest.fixture(autouse=True)
def _english():
    """The source language, whatever the machine reads: these lines are English by construction."""
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _answering(status: int, seen: list | None = None):
    def post(url, payload, headers):
        if seen is not None:
            seen.append((url, payload, headers))
        return status

    return post


def _only(outcomes):
    assert len(outcomes) == 1, outcomes
    return outcomes[0]


def _fields(outcome) -> str:
    return " ".join(filter(None, [outcome.message, outcome.action, outcome.detail]))


def test_a_404_on_the_mounted_url_is_a_failure():
    outcome = _only(check_mcp_urls(BRIDGED, ENV, post=_answering(404)))

    assert outcome.id == CHECK_ID
    assert outcome.severity == Severity.BROKEN
    assert outcome.message == "URL of server vault-library is wrong: the server answers 404"
    assert "/mcp-" in outcome.action


def test_the_failure_line_is_italian_when_the_machine_reads_italian():
    i18n.set_language("it")
    try:
        outcome = _only(check_mcp_urls(BRIDGED, ENV, post=_answering(404)))
    finally:
        i18n.set_language("en")

    assert outcome.message == "URL del server vault-library sbagliato: il server risponde 404"
    assert "Prendi il percorso pubblicato dal server" in outcome.action


def test_a_server_that_answers_initialize_is_a_pass():
    outcome = _only(check_mcp_urls(BRIDGED, ENV, post=_answering(200)))

    assert outcome.severity == Severity.OK
    assert "vault-library" in outcome.message


def test_a_server_that_does_not_answer_is_only_a_warning():
    calls: list = []

    def silent(url, payload, headers):
        calls.append(url)
        raise TimeoutError("timed out")

    outcome = _only(check_mcp_urls(BRIDGED, ENV, post=silent))

    assert outcome.severity == Severity.WARN
    assert "unreachable" in outcome.message
    assert calls == [URL]
    assert SECRET_TOKEN not in _fields(outcome)
    assert SECRET_PATH not in _fields(outcome)


def test_a_network_error_never_echoes_the_token_or_the_path():
    def refusing(url, payload, headers):
        raise OSError(f"connection refused for {URL}")

    outcome = _only(check_mcp_urls(BRIDGED, ENV, post=refusing))

    assert outcome.severity == Severity.WARN
    assert SECRET_PATH not in _fields(outcome)
    assert SECRET_TOKEN not in _fields(outcome)
    assert "http://127.0.0.1:8081/mcp-***" in (outcome.detail or "")


def test_the_initialize_carries_the_declared_bearer_and_the_url_is_masked():
    seen: list = []
    outcome = _only(check_mcp_urls(BRIDGED, ENV, post=_answering(404, seen)))

    url, payload, headers = seen[0]
    assert url == URL
    assert payload["method"] == "initialize"
    assert headers["Authorization"] == f"Bearer {SECRET_TOKEN}"
    assert SECRET_PATH not in _fields(outcome)
    assert "http://127.0.0.1:8081/mcp-***" in (outcome.detail or "")


def test_a_literal_url_with_a_bearer_header_is_probed_too():
    """A non-secret URL is written literally, with the token as a reference in its header."""
    config = {"mcp": {"servers": {"external-remote": {
        "url": "https://api.example.com/mcp",
        "transport": "streamable-http",
        "headers": {"Authorization": "Bearer ${REMOTE_TOKEN}"},
    }}}}
    seen: list = []

    outcome = _only(check_mcp_urls(config, {"REMOTE_TOKEN": "abc123"}, post=_answering(200, seen)))

    assert outcome.severity == Severity.OK
    assert seen[0][2]["Authorization"] == "Bearer abc123"


def test_a_url_that_needs_a_missing_variable_is_left_alone():
    assert check_mcp_urls(BRIDGED, {}, post=_answering(404)) == []


@pytest.mark.parametrize("entry", [
    {"command": "node", "args": ["/server.js"]},
    {"command": "node", "args": ["/bridge.mjs", "not-a-url", "", ""]},
])
def test_a_server_that_is_not_http_is_left_alone(entry):
    config = {"mcp": {"servers": {"local": entry}}}

    assert check_mcp_urls(config, {}, post=_answering(404)) == []
