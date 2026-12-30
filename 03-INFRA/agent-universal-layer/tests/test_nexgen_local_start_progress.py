"""A slow start gives signs of life, and how long it took is kept. The programs are the pretend ones."""
from __future__ import annotations

import http.server
import json
import threading
import time

import pytest

from local_engines_box import Box
from nexgen_core import i18n
from nexgen_local import cli, model_slot, start_progress
from nexgen_local.models_config import load_models


@pytest.fixture
def box(tmp_path, monkeypatch):
    i18n.set_language("en")
    made = Box(tmp_path, monkeypatch)
    yield made
    made.close()
    i18n.set_language(None)


@pytest.fixture
def slow(monkeypatch):
    """A start that takes a little while, with the half minute made short."""
    real = model_slot.start_model

    def start(spec, abort=None):
        time.sleep(0.6)
        return real(spec, abort)

    monkeypatch.setattr(model_slot, "start_model", start)
    monkeypatch.setattr(start_progress, "PERIOD_SECONDS", 0.1)


def test_without_json_a_slow_start_says_how_long_and_what_the_program_reports(box: Box, slow, capsys):
    box.declare(box.llama_row("tiny"))

    assert cli.main(["use", "tiny"]) == 0

    lines = capsys.readouterr().out.splitlines()
    beats = [line for line in lines if line.startswith("tiny: still starting after ")]
    assert beats and "seconds (" in beats[0]
    assert lines[-1].startswith("tiny is running")


def test_the_state_is_what_the_program_says_even_while_it_refuses(box: Box):
    class Loading(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(503)
            self.end_headers()
            self.wfile.write(b'{"status": "loading 40%"}')

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Loading)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    box.declare(box.llama_row("tiny", port=server.server_address[1]))
    try:
        assert start_progress.reported(load_models()[0]) == "loading 40%"
    finally:
        server.shutdown()
        server.server_close()
    assert start_progress.reported(load_models()[0]) == "no answer yet"


def test_with_json_there_is_one_object_with_the_seconds_and_status_keeps_them(box: Box, slow, capsys):
    box.declare(box.llama_row("tiny"))

    code = cli.main(["use", "tiny", "--json"])

    out = capsys.readouterr().out
    assert code == 0 and len(out.splitlines()) == 1
    seconds = json.loads(out)["seconds"]
    assert isinstance(seconds, int) and seconds >= 0
    assert box.run(capsys, "status")[1]["models"][0]["last_start_seconds"] == seconds
    assert cli.main(["status"]) == 0
    assert f"last start took {seconds} s" in capsys.readouterr().out
