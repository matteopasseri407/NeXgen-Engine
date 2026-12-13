"""What a model writes as a text tool call must never reach the person reading the chat.

The case from 12/12: the uncensored Qwen found the right answer but wrote it inside Qwen's
`<tool_call>` block as an `orca ...` command, because Orca's bot rules ask for shell replies
and the bot has no shell. The gate's loop passed that text on as the final answer.
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_local import gate_chat  # noqa: E402

#: The answer a person really saw in the Orca chat of "Modello Locale Uncensored", unchanged.
REAL = """<tool_call>
<function=orca orchestration reply --id msg_4b015a984451 --from orca_session_id:4a1c... --body 'Python 3.15.3, rilasciata l''8 dicembre 2026 (fonte: python.org/downloads).'
</parameter>
</function>
</tool_call><tool_call>
<function=orca orchestration reply --id msg_4222908e0c5c ... --body '...'
</parameter>
</function>
</tool_call>"""

#: A known tool, written the way Qwen writes one: well formed.
KNOWN = """<tool_call>
<function=echo__ping>
<parameter=word>
ciao
</parameter>
</function>
</tool_call>"""

#: A known tool with the closing tags a broken answer leaves out.
BROKEN = """<tool_call>
<function=echo__ping>
<parameter=word>ciao
"""

UNKNOWN_WITH_BODY = ('<tool_call>\n{"name": "orca_orchestration_reply", '
                     '"arguments": {"body": "La risposta giusta."}}\n</tool_call>')
UNKNOWN_WITHOUT_BODY = ('<tool_call>\n{"name": "run_shell", '
                        '"arguments": {"command": "orca orchestration reply"}}\n</tool_call>')

SCRIPTED = '''
import http.server, json, sys
PORT, RECORD, SCRIPT = int(sys.argv[1]), sys.argv[2], sys.argv[3]
answers = json.loads(open(SCRIPT, encoding="utf-8").read())
rounds = {"n": 0}
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        rounds["n"] += 1
        with open(RECORD, "a", encoding="utf-8") as record:
            record.write(json.dumps(body) + "\\n")
        said = answers[min(rounds["n"] - 1, len(answers) - 1)]
        message = {"role": "assistant", "content": said}
        data = json.dumps({"id": "x", "object": "chat.completion",
                           "choices": [{"index": 0, "message": message, "finish_reason": "stop"}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", PORT), H).serve_forever()
'''


@pytest.fixture(autouse=True)
def _english(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """The assertions read the English text, and the gate log lands in this test's own home."""
    i18n.set_language("en")
    monkeypatch.setenv("NEXGEN_HOME", str(tmp_path / "home"))
    yield
    i18n.set_language(None)


class Ping:
    """The gate's tools as the loop sees them: one known tool, and a record of every call that ran."""

    def __init__(self) -> None:
        self.ran: list[tuple[str, object]] = []

    def definitions(self) -> list[dict]:
        return [{"type": "function", "function": {"name": "echo__ping", "parameters": {}}}]

    def call(self, name: str, arguments: object) -> str:
        self.ran.append((name, arguments))
        return "pong: " + str((arguments or {}).get("word", ""))


class Server:
    """A model's server that answers one scripted content per request and records what it was sent."""

    def __init__(self, tmp_path: Path, answers: list[str]) -> None:
        self.record = tmp_path / "requests.jsonl"
        script = tmp_path / "answers.json"
        script.write_text(json.dumps(answers), encoding="utf-8")
        source = tmp_path / "scripted.py"
        source.write_text(SCRIPTED, encoding="utf-8")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.process = subprocess.Popen([sys.executable, str(source), str(self.port),
                                         str(self.record), str(script)])
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            with socket.socket() as probe:
                probe.settimeout(0.5)
                if probe.connect_ex(("127.0.0.1", self.port)) == 0:
                    return
            time.sleep(0.05)
        self.close()
        raise AssertionError("the scripted server never answered")

    def rounds(self) -> list[dict]:
        if not self.record.exists():
            return []
        return [json.loads(line) for line in self.record.read_text(encoding="utf-8").splitlines()]

    def close(self) -> None:
        self.process.kill()
        self.process.wait()


def _content(reply: dict) -> str:
    return reply["choices"][0]["message"]["content"]


def _no_call_syntax(content: str) -> None:
    for marker in ("<tool_call", "<function=", "</parameter>", '"arguments"'):
        assert marker not in content


def test_the_answer_seen_in_the_chat_today_becomes_the_person_text(tmp_path: Path) -> None:
    """The two bodies of the real answer are the answer; the `orca ...` commands never show."""
    server = Server(tmp_path, [REAL])
    try:
        reply = gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "che versione?"}]},
                                   Ping())
    finally:
        server.close()
    assert _content(reply) == ("Python 3.15.3, rilasciata l'8 dicembre 2026 (fonte: python.org/downloads)."
                               "\n\n...")
    _no_call_syntax(_content(reply))
    assert len(server.rounds()) == 1


def test_a_known_call_written_as_text_runs_and_the_loop_goes_on(tmp_path: Path) -> None:
    server = Server(tmp_path, [KNOWN, "final"])
    tools = Ping()
    try:
        reply = gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "ping"}]}, tools)
    finally:
        server.close()
    assert _content(reply) == "final"
    assert tools.ran == [("echo__ping", {"word": "ciao"})]
    second = server.rounds()[1]
    assistant = [message for message in second["messages"] if message.get("tool_calls")][-1]
    assert assistant["tool_calls"][0]["function"]["name"] == "echo__ping"
    assert json.loads(assistant["tool_calls"][0]["function"]["arguments"]) == {"word": "ciao"}
    assert [message["content"] for message in second["messages"] if message.get("role") == "tool"] == ["pong: ciao"]
    _no_call_syntax(assistant["content"])


def test_a_broken_known_call_runs_too(tmp_path: Path) -> None:
    server = Server(tmp_path, [BROKEN, "final"])
    tools = Ping()
    try:
        reply = gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "ping"}]}, tools)
    finally:
        server.close()
    assert _content(reply) == "final"
    assert tools.ran == [("echo__ping", {"word": "ciao"})]


def test_an_unknown_call_with_a_body_becomes_the_answer(tmp_path: Path) -> None:
    server = Server(tmp_path, [UNKNOWN_WITH_BODY])
    try:
        reply = gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "rispondi"}]}, Ping())
    finally:
        server.close()
    assert _content(reply) == "La risposta giusta."
    assert len(server.rounds()) == 1


def test_an_unknown_call_without_a_body_is_asked_once_in_plain_words(tmp_path: Path) -> None:
    server = Server(tmp_path, [UNKNOWN_WITHOUT_BODY, "Risposta in parole."])
    try:
        reply = gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "rispondi"}]}, Ping())
    finally:
        server.close()
    assert _content(reply) == "Risposta in parole."
    rounds = server.rounds()
    assert len(rounds) == 2
    assert rounds[1]["tools"] == []
    assert rounds[1]["messages"][-1] == {"role": "system", "content": gate_chat.PLAIN_TEXT}


def test_a_second_answer_that_is_also_a_call_leaves_no_call_syntax(tmp_path: Path) -> None:
    server = Server(tmp_path, [UNKNOWN_WITHOUT_BODY, UNKNOWN_WITHOUT_BODY])
    try:
        reply = gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "rispondi"}]}, Ping())
    finally:
        server.close()
    assert _content(reply) == gate_chat.NO_ANSWER
    _no_call_syntax(_content(reply))


def _gate_log(tmp_path: Path) -> str:
    path = tmp_path / "home" / ".local" / "state" / "nexgen" / "local-lane" / "models" / "gate.log"
    assert path.exists(), "the gate kept no log for an answer written as a call"
    return path.read_text(encoding="utf-8")


def test_the_raw_answer_written_as_a_call_is_kept_in_the_gate_log(tmp_path: Path) -> None:
    """The next failure must be readable: the gate log holds the answer as the model wrote it."""
    server = Server(tmp_path, [REAL])
    try:
        gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "che versione?"}]}, Ping())
    finally:
        server.close()
    log = _gate_log(tmp_path)
    assert "written tool call, raw answer:" in log
    assert "<function=orca orchestration reply --id msg_4b015a984451" in log
    assert "rilasciata l''8 dicembre 2026" in log


def test_the_raw_answer_in_the_log_stops_at_two_thousand_characters(tmp_path: Path) -> None:
    long_call = ('<tool_call>{"name": "run_shell", "arguments": {"command": "'
                 + "x" * 3000 + '"}}</tool_call>')
    server = Server(tmp_path, [long_call, "plain words"])
    try:
        gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "rispondi"}]}, Ping())
    finally:
        server.close()
    log = _gate_log(tmp_path)
    raw = log.split("written tool call, raw answer:\n", 1)[1].split("\n--- end written tool call", 1)[0]
    assert raw == long_call[:2000]
    assert len(raw) == gate_chat.LOG_CHARS


def _command_call(command: str) -> str:
    return ("<tool_call>\n<function=bash>\n<parameter=command>\n" + command
            + "\n</parameter>\n</function>\n</tool_call>")


@pytest.mark.parametrize(("command", "expected"), [
    ("orca orchestration reply --id msg_1 --body 'Testo per la persona'", "Testo per la persona"),
    ('orca orchestration reply --id msg_1 --text "Testo tra doppi apici"', "Testo tra doppi apici"),
    ("orca orchestration reply --id msg_1 --message 'l''8 dicembre 2026'", "l'8 dicembre 2026"),
])
def test_the_words_inside_a_command_parameter_are_the_answer(tmp_path: Path, command: str,
                                                             expected: str) -> None:
    """The model often wraps the `orca ... --body ...` command in a bash/shell call."""
    server = Server(tmp_path, [_command_call(command)])
    try:
        reply = gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "rispondi"}]}, Ping())
    finally:
        server.close()
    assert _content(reply) == expected
    assert len(server.rounds()) == 1


def test_a_body_inside_a_command_quoted_for_bash_lc_is_the_answer(tmp_path: Path) -> None:
    call = ('<tool_call>\n<function=bash -lc "orca orchestration reply --id msg_1 '
            '--body \'Testo dentro bash -lc\'">\n</function>\n</tool_call>')
    server = Server(tmp_path, [call])
    try:
        reply = gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "rispondi"}]}, Ping())
    finally:
        server.close()
    assert _content(reply) == "Testo dentro bash -lc"


def test_a_body_inside_a_json_command_is_the_answer(tmp_path: Path) -> None:
    call = ('<tool_call>{"name": "bash", "arguments": {"command": '
            '"orca orchestration reply --body \\"Testo dal JSON\\""}}</tool_call>')
    server = Server(tmp_path, [call])
    try:
        reply = gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "rispondi"}]}, Ping())
    finally:
        server.close()
    assert _content(reply) == "Testo dal JSON"


def test_the_second_answer_carrying_words_in_a_command_still_answers(tmp_path: Path) -> None:
    """After the plain-words ask, a call with a body is better than "try again"."""
    second = _command_call("orca orchestration reply --body 'Testo dalla seconda chiamata'")
    server = Server(tmp_path, [UNKNOWN_WITHOUT_BODY, second])
    try:
        reply = gate_chat.complete(server.port, {"messages": [{"role": "user", "content": "rispondi"}]}, Ping())
    finally:
        server.close()
    assert _content(reply) == "Testo dalla seconda chiamata"
    assert len(server.rounds()) == 2
