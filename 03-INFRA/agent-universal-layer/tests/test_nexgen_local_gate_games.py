"""A game takes the card back from a model the gate started, even in the middle of a start or an answer.

The models are tiny scripts that open a local port and the game is a stubbed process list: nothing
real is started. The watcher's interval is shortened so a test takes seconds.
"""
from __future__ import annotations

import http.client
import json
import subprocess
import sys
import threading
import time

import pytest
from test_nexgen_local_gate import Box, _answers, _post, _wait, box  # noqa: F401 - `box` is the fixture

from nexgen_core import i18n
from nexgen_local import gate, models_config, video_memory

SENTENCE = "The video card is busy: try again later"

#: A model that writes slowly: one event every 0.1 s when streaming, one late reply otherwise.
SLOW = '''
import http.server, json, sys, time
PORT, NAME = int(sys.argv[1]), sys.argv[2]
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_GET(self):
        if self.path == "/quit":
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
            import os, threading; threading.Timer(0.1, os._exit, (0,)).start(); return
        data = json.dumps({"object": "list", "data": [{"id": NAME}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if body.get("stream"):
            self.send_response(200); self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
            for n in range(100):
                event = ("data: " + json.dumps({"choices": [{"index": 0, "delta": {"content": "w%d " % n}}]}) + "\\n\\n").encode()
                self.wfile.write(b"%X\\r\\n%s\\r\\n" % (len(event), event)); self.wfile.flush(); time.sleep(0.1)
            self.wfile.write(b"0\\r\\n\\r\\n"); return
        time.sleep(20)
        data = json.dumps({"choices": [{"index": 0, "message": {"role": "assistant", "content": "late"}}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
'''

#: A model that takes a while to open its port, as a real one loading does.
LOADING = '''
import runpy, sys, time
time.sleep(12)
sys.argv = [sys.argv[0], *sys.argv[1:]]
runpy.run_path(__file__.replace("loading.py", "upstream.py"), run_name="__main__")
'''


class Card:
    """The stubbed process list: `game()` opens the game, `looks` counts how often the list was read."""

    def __init__(self, monkeypatch) -> None:
        self.running: set[str] = set()
        self.looks = 0
        monkeypatch.setattr(video_memory, "_running_images", self._images)

    def _images(self) -> set[str]:
        self.looks += 1
        return set(self.running)

    def game(self) -> None:
        self.running = {"forzahorizon6"}


def _game_once(card: "Card", condition) -> None:
    """Open the game as soon as `condition` holds: a time would race the start of the model."""
    def watch() -> None:
        if _wait(condition, 20):
            time.sleep(0.5)
            card.game()

    threading.Thread(target=watch, daemon=True).start()


def _opens_after_the_first_look(monkeypatch) -> list[int]:
    """A game that is not there at the first look and is there at every later one: no clock, no thread."""
    looks: list[int] = []

    def images() -> set[str]:
        looks.append(1)
        return set() if len(looks) == 1 else {"forzahorizon6"}

    monkeypatch.setattr(video_memory, "_running_images", images)
    return looks


@pytest.fixture
def card(box: Box, monkeypatch) -> Card:  # noqa: F811
    (box.tmp / "slow.py").write_text(SLOW, encoding="utf-8")
    (box.tmp / "loading.py").write_text(LOADING, encoding="utf-8")
    monkeypatch.setattr(getattr(gate, "gate_model", gate), "GAME_CHECK_SECONDS", 0.2, raising=False)
    return Card(monkeypatch)


@pytest.fixture
def serving(box: Box):  # noqa: F811
    """Run the gate on what the box declared, until the test ends."""
    running: list[tuple[threading.Event, threading.Thread]] = []

    def start(*entries: str, head: str = "") -> int:
        box.declare(*entries)
        box.file.write_text(head + box.file.read_text(encoding="utf-8"), encoding="utf-8")
        stop = threading.Event()
        thread = threading.Thread(target=gate.serve, args=(models_config.load_models(), stop),
                                  kwargs={"say": lambda line: None}, daemon=True)
        thread.start()
        running.append((stop, thread))
        port = box.gate_ports["alpha"]
        assert _wait(lambda: gate.answers(port, "alpha"))
        return port

    yield start
    for stop, thread in running:
        stop.set()
        thread.join(30)


def _ask(port: int, stream: bool) -> tuple[http.client.HTTPConnection, http.client.HTTPResponse]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=40)
    connection.request("POST", "/v1/chat/completions", body=json.dumps({"stream": stream, "messages": []}),
                       headers={"Content-Type": "application/json"})
    return connection, connection.getresponse()


def _busy(status: int, headers, body: bytes) -> None:
    assert status == 503
    assert headers.get("x-should-retry") == "false"
    assert json.loads(body)["error"]["message"] == SENTENCE


def test_a_game_stops_the_model_the_gate_started(box: Box, card: Card, serving) -> None:  # noqa: F811
    port = serving(box.entry("alpha", gate_block=box.gate_block("alpha")))
    assert _post(port, {"messages": []})[0] == 200
    card.game()
    assert _wait(lambda: not _answers(box.ports["alpha"]), 10)
    assert _wait(lambda: gate.started_by_gate() == {}, 10)


def test_a_new_request_is_refused_while_the_model_is_still_up(box: Box, card: Card, serving, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setattr(getattr(gate, "gate_model", gate), "GAME_CHECK_SECONDS", 600, raising=False)
    port = serving(box.entry("alpha", gate_block=box.gate_block("alpha")))
    assert _post(port, {"messages": []})[0] == 200
    card.game()
    connection, reply = _ask(port, stream=False)
    _busy(reply.status, reply.headers, reply.read())
    connection.close()


def test_a_game_ends_a_long_answer_with_the_sentence_and_a_clean_close(box: Box, card: Card, serving) -> None:  # noqa: F811
    port = serving(box.entry("alpha", gate_block=box.gate_block("alpha"), script="slow.py"))
    connection, reply = _ask(port, stream=True)
    text = reply.read1(65536)
    began = time.monotonic()
    card.game()
    text += reply.read()  # raises IncompleteRead if the gate drops the connection half way
    connection.close()
    assert time.monotonic() - began < 8
    events = [line[6:] for line in text.split(b"\n\n") if line.startswith(b"data: ")]
    assert events[-1] == b"[DONE]"
    parsed = [json.loads(event) for event in events[:-1]]  # no event was cut in half
    assert parsed[-2]["choices"][0]["delta"]["content"] == "\n\n" + SENTENCE
    assert parsed[-1]["choices"][0]["finish_reason"] == "stop"  # an ended answer is nothing a client retries
    assert not any("error" in event for event in parsed)
    assert b"w99 " not in text
    assert _wait(lambda: not _answers(box.ports["alpha"]), 10)


def test_a_game_refuses_an_answer_not_yet_begun(box: Box, card: Card, serving) -> None:  # noqa: F811
    port = serving(box.entry("alpha", gate_block=box.gate_block("alpha"), script="slow.py"))
    _game_once(card, lambda: _answers(box.ports["alpha"]))
    began = time.monotonic()
    connection, reply = _ask(port, stream=False)
    _busy(reply.status, reply.headers, reply.read())
    assert time.monotonic() - began < 15  # the model would answer after twenty seconds
    connection.close()


def test_a_game_ends_a_turn_of_the_tool_loop(box: Box, card: Card, serving) -> None:  # noqa: F811
    tools = ("      tools:\n        - name: echo\n"
             f"          command: [{json.dumps(sys.executable)}, {json.dumps(str(box.tmp / 'mcp_server.py'))}]\n"
             "          allow: [ping]\n")
    port = serving(box.entry("alpha", gate_block=box.gate_block("alpha", tools=tools), script="slow.py"))
    _game_once(card, lambda: _answers(box.ports["alpha"]))
    connection, reply = _ask(port, stream=True)
    _busy(reply.status, reply.headers, reply.read())
    connection.close()


def test_a_game_that_starts_while_the_model_loads_cancels_the_start(box: Box, card: Card, serving, monkeypatch) -> None:  # noqa: F811
    """The first look, before the start, finds no game; the watcher's next one, during the load, finds it."""
    port = serving(box.entry("alpha", gate_block=box.gate_block("alpha"), script="loading.py"))
    looks = _opens_after_the_first_look(monkeypatch)
    began = time.monotonic()
    connection, reply = _ask(port, stream=False)
    _busy(reply.status, reply.headers, reply.read())
    assert time.monotonic() - began < 10  # the model needs twelve seconds: the start was not waited for
    connection.close()
    assert len(looks) >= 2
    time.sleep(13)
    assert not _answers(box.ports["alpha"]) and gate.started_by_gate() == {}


def test_a_start_that_ends_before_the_next_look_is_still_undone(box: Box, card: Card, serving, monkeypatch) -> None:  # noqa: F811
    """Seen on the real machine: the load ended between two looks and the request was served.

    The game is not there at the look before the start and is there from the next one, with no clock
    involved: the watcher is kept quiet, so only the start itself can notice."""
    monkeypatch.setattr(getattr(gate, "gate_model", gate), "GAME_CHECK_SECONDS", 600, raising=False)
    port = serving(box.entry("alpha", gate_block=box.gate_block("alpha")))
    looks = _opens_after_the_first_look(monkeypatch)
    assert not _answers(box.ports["alpha"])  # nothing else holds the model's port
    connection, reply = _ask(port, stream=False)
    _busy(reply.status, reply.headers, reply.read())
    connection.close()
    assert len(looks) == 2
    assert not _answers(box.ports["alpha"]) and gate.started_by_gate() == {}


def test_a_model_started_by_hand_is_left_alone(box: Box, card: Card, serving) -> None:  # noqa: F811
    hand = subprocess.Popen([sys.executable, str(box.tmp / "upstream.py"), str(box.ports["alpha"]), "alpha"])
    try:
        assert _wait(lambda: _answers(box.ports["alpha"]))
        port = serving(box.entry("alpha", gate_block=box.gate_block("alpha")))
        card.game()
        time.sleep(1.0)
        assert _post(port, {"messages": []})[0] == 200
        assert _answers(box.ports["alpha"])
    finally:
        hand.kill()
        hand.wait()


def test_no_declared_games_changes_nothing(box: Box, card: Card, serving) -> None:  # noqa: F811
    port = serving(box.entry("alpha", gate_block=box.gate_block("alpha")), head="game_processes: []\n")
    card.game()
    assert _post(port, {"messages": []})[0] == 200
    time.sleep(1.0)
    assert _post(port, {"messages": []})[0] == 200
    assert _answers(box.ports["alpha"]) and card.looks == 0


def test_with_the_models_off_the_games_are_not_looked_for(box: Box, card: Card, serving) -> None:  # noqa: F811
    serving(box.entry("alpha", gate_block=box.gate_block("alpha")))
    time.sleep(1.0)
    assert card.looks == 0


def test_the_sentence_is_the_italian_one() -> None:
    i18n.set_language("it")
    assert i18n.t(SENTENCE) == "scheda video occupata, riprova più tardi"
