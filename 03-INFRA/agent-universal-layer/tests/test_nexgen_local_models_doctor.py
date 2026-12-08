"""The doctor's local-models check: silent without a declaration file, honest with one."""
from __future__ import annotations

import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core.checks.local_models_checks import check_local_models  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402


@pytest.fixture(autouse=True)
def _english():
    """The assertions read the English text, whatever language the machine speaks."""
    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class _Ok(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


def _declare(path: Path, ports: list[int], start: str) -> None:
    rows = "".join(
        f"  - name: m{port}\n    start: [{start!r}]\n    health: http://127.0.0.1:{port}/v1/models\n"
        f"    opencode_model: local/m{port}\n"
        for port in ports
    )
    path.write_text("models:\n" + rows, encoding="utf-8")


@pytest.fixture
def declared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    file = tmp_path / "local-models.yaml"
    monkeypatch.setenv("NEXGEN_LOCAL_MODELS", str(file))
    return file


def test_the_check_is_silent_without_a_file(declared: Path) -> None:
    assert check_local_models() is None


def test_a_valid_file_with_found_programs_is_green(declared: Path) -> None:
    _declare(declared, [_free_port()], sys.executable)
    outcome = check_local_models()
    assert outcome is not None and outcome.severity == Severity.OK


def test_a_broken_file_warns_with_the_reason(declared: Path) -> None:
    declared.write_text("models: [", encoding="utf-8")
    outcome = check_local_models()
    assert outcome.severity == Severity.WARN and "not valid YAML" in outcome.message


def test_a_start_program_that_does_not_exist_warns(declared: Path) -> None:
    _declare(declared, [_free_port()], "no-such-program-anywhere")
    outcome = check_local_models()
    assert outcome.severity == Severity.WARN and "no-such-program-anywhere" in outcome.message


def test_a_model_answering_outside_the_lock_warns_and_a_held_one_does_not(
    declared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nexgen_local import model_slot

    monkeypatch.setattr(model_slot, "lane_state_dir", lambda: tmp_path / "lane")
    server = HTTPServer(("127.0.0.1", 0), _Ok)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_address[1]
        _declare(declared, [port], sys.executable)
        by_hand = check_local_models()
        model_slot._mark_use(f"m{port}", 15)
        held = check_local_models()
    finally:
        server.shutdown()
        server.server_close()

    assert by_hand.severity == Severity.WARN and "outside the lock" in by_hand.message
    assert held.severity == Severity.OK


def test_two_models_answering_together_warn(declared: Path) -> None:
    servers = [HTTPServer(("127.0.0.1", 0), _Ok) for _ in range(2)]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        _declare(declared, [s.server_address[1] for s in servers], sys.executable)
        outcome = check_local_models()
        assert outcome.severity == Severity.WARN and "answer at the same time" in outcome.message
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()
