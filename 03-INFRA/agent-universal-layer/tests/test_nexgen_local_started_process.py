"""A process id read from `started.json` is closed only when it is still the process nexgen started.

Every process here is a throwaway Python that sleeps or the pretend Unsloth server: nothing real is
started or stopped.
"""
from __future__ import annotations

import http.server
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from local_engines_box import Box  # noqa: E402

from nexgen_core import i18n  # noqa: E402
from nexgen_core.processes import no_window_kwargs  # noqa: E402
from nexgen_local import model_process, slot_state, video_memory  # noqa: E402


@pytest.fixture
def box(tmp_path, monkeypatch):
    i18n.set_language("en")
    made = Box(tmp_path, monkeypatch)
    yield made
    made.close()
    i18n.set_language(None)


@pytest.fixture
def bystander():
    """A program that has nothing to do with nexgen, in a group of its own as a reused id could be."""
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], start_new_session=True,
                            stdin=subprocess.DEVNULL, **no_window_kwargs())
    yield proc
    proc.kill()
    proc.wait(timeout=10)


@pytest.fixture
def answering(box: Box):
    """A declared model with no stop command that answers, served from this test and not by any child."""

    class Health(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Health)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    box.declare({"name": "alpha", "start": [sys.executable, "-c", "pass"], "opencode_model": "local/alpha",
                 "health": f"http://127.0.0.1:{server.server_address[1]}/v1/models"})
    yield "alpha"
    server.shutdown()
    server.server_close()


def _record(name: str, **row) -> None:
    slot_state.write("started.json", {name: row, "other": {"pid": 1}})


def _alive_after_a_moment(proc: subprocess.Popen) -> bool:
    time.sleep(0.5)
    return proc.poll() is None


def _assert_nothing_closed(box: Box, capsys, bystander) -> None:
    code, out = box.run(capsys, "stop")

    assert _alive_after_a_moment(bystander)
    assert (code, out["error"]) == (1, "stop_failed")
    assert f"process {bystander.pid} is not the one nexgen started" in out["message"]
    assert "nothing was closed" in out["message"]
    assert slot_state.read("started.json") == {"other": {"pid": 1}}


def test_a_reused_id_with_another_creation_date_is_left_alone(box: Box, capsys, answering, bystander):
    _record(answering, pid=bystander.pid, created="long-ago", exe=sys.executable)

    _assert_nothing_closed(box, capsys, bystander)


def test_a_record_that_cannot_prove_whose_the_id_is_closes_nothing(box: Box, capsys, answering, bystander):
    _record(answering, pid=bystander.pid, started_at="2026-01-01T00:00:00+00:00")

    _assert_nothing_closed(box, capsys, bystander)


def test_another_program_under_the_same_creation_date_is_left_alone(box: Box, capsys, answering, bystander):
    found = model_process.identity(bystander.pid)
    _record(answering, pid=bystander.pid, created=found["created"], exe=str(box.tmp / "llama-server"))

    _assert_nothing_closed(box, capsys, bystander)


def test_the_process_that_matches_its_record_is_closed(box: Box, capsys, answering, bystander):
    _record(answering, pid=bystander.pid, **model_process.identity(bystander.pid))

    box.run(capsys, "stop")

    bystander.wait(timeout=10)
    assert bystander.poll() is not None


def test_a_process_that_is_gone_has_no_identity_and_its_record_is_removed(box: Box, capsys, answering):
    gone = subprocess.Popen([sys.executable, "-c", "pass"], **no_window_kwargs())
    gone.wait(timeout=30)
    _record(answering, pid=gone.pid, created="then", exe=sys.executable)

    assert model_process.identity(gone.pid) == {}
    code, out = box.run(capsys, "stop")

    assert code == 1 and "nothing was closed" in out["message"]
    assert "alpha" not in slot_state.read("started.json")


def test_unsloth_unloads_and_leaves_a_reused_id_alone(box: Box, capsys, bystander):
    box.declare(box.unsloth_row("open"))
    assert box.run(capsys, "use", "open")[0] == 0
    server = slot_state.read("started.json")["open"]
    slot_state.write("started.json", {"open": {**server, "pid": bystander.pid, "created": "long-ago"}})
    try:
        code, out = box.run(capsys, "stop")

        assert _alive_after_a_moment(bystander)
        assert code == 0 and out["stopped"] == ["open"]
        assert "nothing was closed" in json.dumps(out["notes"])
        assert slot_state.read("started.json") == {}
    finally:
        model_process.kill_tree(server["pid"])


def test_a_start_records_what_identifies_the_process_that_is_running(box: Box, capsys):
    box.declare(box.llama_row("small"))
    assert box.run(capsys, "use", "small")[0] == 0

    record = slot_state.read("started.json")["small"]

    assert record["created"] and record["exe"]
    assert model_process.identity(record["pid"]) == {"created": record["created"], "exe": record["exe"]}


def test_what_ps_and_nvidia_smi_print_is_read_as_utf8_whatever_the_machine_speaks(monkeypatch):
    asked: list[tuple] = []

    def fake_run(argv, **kwargs):
        asked.append((kwargs.get("encoding"), kwargs.get("errors")))
        return SimpleNamespace(stdout="4096" + chr(10))

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(video_memory.shutil, "which", lambda name: "nvidia-smi")
    assert video_memory._detected() == 4.0
    monkeypatch.setattr(model_process.Path, "exists", lambda self: False)  # no /proc: the `ps` way
    model_process._posix_identity(1)

    assert asked == [("utf-8", "replace")] * 3
