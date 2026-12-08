"""The doctor's local-models check: silent without a declaration file, honest with one."""
from __future__ import annotations

import socket
import sys
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(Path(__file__).resolve().parent))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from local_engines_box import Box  # noqa: E402

from nexgen_core import i18n  # noqa: E402
from nexgen_core.checks.local_models_checks import check_local_models  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402
from nexgen_local import slot_state  # noqa: E402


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
    from nexgen_local import slot_state

    monkeypatch.setattr(slot_state, "lane_state_dir", lambda: tmp_path / "lane")
    server = HTTPServer(("127.0.0.1", 0), _Ok)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_address[1]
        _declare(declared, [port], sys.executable)
        by_hand = check_local_models()
        slot_state.mark_use(f"m{port}", 15, {f"m{port}"})
        held = check_local_models()
    finally:
        server.shutdown()
        server.server_close()

    assert by_hand.severity == Severity.WARN and "outside the lock" in by_hand.message
    assert held.severity == Severity.OK


def test_llama_servers_turned_on_with_use_are_never_called_outside_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    """`use` takes the lock for what it starts, the second model that fits beside the first included."""
    box = Box(tmp_path, monkeypatch)
    try:
        box.declare(box.llama_row("small", vram_gb=4), box.llama_row("tiny", vram_gb=4), gpu_vram_gb=12)
        for name in ("small", "tiny"):
            assert box.run(capsys, "use", name)[0] == 0

        outcome = check_local_models()
        status = box.run(capsys, "status")[1]

        assert status["outside_the_lock"] == [] and status["safe"] is True
        assert outcome.severity == Severity.OK, outcome.message
    finally:
        box.close()


def _expire(minutes: int) -> None:
    """Move every use on record into the past, as time would."""
    past = (slot_state.now() - timedelta(minutes=minutes, seconds=5)).isoformat(timespec="seconds")
    row = slot_state.read("usage.json")
    slot_state.write("usage.json", {**row, "until": past, "uses": {name: past for name in row["uses"]}})


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    made = Box(tmp_path, monkeypatch)
    yield made
    made.close()


def test_a_server_use_started_is_information_after_its_use_ended(box: Box, capsys) -> None:
    box.declare(box.llama_row("small"))
    assert box.run(capsys, "use", "small")[0] == 0
    _expire(20)

    outcome = check_local_models()

    assert outcome.severity == Severity.OK, outcome.message
    assert "small is still running, its use ended 20 min ago" in outcome.message
    assert "nexgen local stop" in outcome.message and "outside the lock" not in outcome.message
    assert box.run(capsys, "status")[1]["outside_the_lock"] == ["small"], "status stays as it was"


def test_the_end_of_a_use_is_remembered_when_a_second_model_is_turned_on(box: Box, capsys) -> None:
    box.declare(box.llama_row("small", vram_gb=4), box.llama_row("tiny", vram_gb=4), gpu_vram_gb=12)
    assert box.run(capsys, "use", "small")[0] == 0
    _expire(7)
    assert box.run(capsys, "use", "tiny")[0] == 0

    outcome = check_local_models()

    assert outcome.severity == Severity.OK, outcome.message
    assert "small is still running, its use ended 7 min ago" in outcome.message
    assert "tiny is still running" not in outcome.message


def test_a_record_that_is_not_the_running_process_still_warns(box: Box, capsys) -> None:
    box.declare(box.llama_row("small"))
    assert box.run(capsys, "use", "small")[0] == 0
    record = slot_state.started("small")
    slot_state.write("started.json", {"small": {**record, "created": "long-ago"}})
    _expire(3)
    try:
        outcome = check_local_models()
    finally:
        slot_state.write("started.json", {"small": record})

    assert outcome.severity == Severity.WARN and "outside the lock" in outcome.message


def test_strata_whose_server_is_not_the_recorded_process_still_warns(box: Box, capsys) -> None:
    box.declare(box.strata_row("big", "app-1", "qwen-big"))
    assert box.run(capsys, "use", "big")[0] == 0
    _expire(3)

    outcome = check_local_models()

    assert outcome.severity == Severity.WARN and "outside the lock" in outcome.message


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
