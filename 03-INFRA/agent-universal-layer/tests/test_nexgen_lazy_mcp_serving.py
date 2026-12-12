"""lazy-mcp serving: concurrent requests, visible failure causes, a filtered child environment, read/write split.

Found on a real machine: one slow call held a ping and a call to another server until it finished (a
600-second tool timeout would have frozen every server behind it for ten minutes); one server
died on an import error and the proxy answered "tool not found", with the cause thrown
away; every child inherited every token in the proxy's environment; and one tool carried both reads and
writes, so a CLI permission for it was all or nothing.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from test_nexgen_lazy_mcp import LAZY_MCP, _stop_waiter, _write_manifest

# A server whose tools sleep for as long as the arguments say, and which can report its environment.
SLOW_SERVER = r"""
import json, os, sys, time
TOOLS = [
  {"name": "sleep", "description": "sleeps", "inputSchema": {"type": "object", "properties": {"s": {"type": "number"}}}},
  {"name": "env", "description": "reports names", "inputSchema": {"type": "object", "properties": {}}},
  {"name": "write", "description": "writes", "inputSchema": {"type": "object", "properties": {}}},
]
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    m, rid = req.get("method"), req.get("id")
    if m in ("initialize", "notifications/initialized", "ping"):
        continue
    if m == "tools/list":
        out = {"jsonrpc": "2.0", "id": rid, "result": {"resultType": "complete", "tools": TOOLS}}
    elif m == "tools/call":
        p = req["params"]
        if p["name"] == "sleep":
            time.sleep(float(p["arguments"].get("s", 0)))
            text = "slept"
        elif p["name"] == "env":
            text = json.dumps(sorted(os.environ))
        else:
            text = "wrote"
        out = {"jsonrpc": "2.0", "id": rid, "result": {"resultType": "complete", "content": [{"type": "text", "text": text}]}}
    else:
        out = {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "nf"}}
    sys.stdout.write(json.dumps(out) + "\n")
    sys.stdout.flush()
"""

DYING_SERVER = r"""
import sys
sys.stderr.write("Traceback (most recent call last):\n  File 'x.py', line 1\nModuleNotFoundError: No module named 'mcp'\n")
sys.stderr.flush()
sys.exit(1)
"""


def manifest(servers: dict[str, dict]) -> str:
    out = ["schema_version: 1", "retired_servers: []", "servers:"]
    for name, spec in servers.items():
        out += [f"  {name}:", "    exposure: lazy", "    command: python3",
                f"    args: [\"-c\", {json.dumps(spec['code'])}]"]
        if spec.get("readonly_tools"):
            out.append(f"    readonly_tools: {json.dumps(spec['readonly_tools'])}")
        if spec.get("readonly"):
            out.append("    readonly: true")
        if spec.get("env"):
            out.append("    env: " + json.dumps(spec["env"]))
        out.append("    timeouts: { startup: 10, tool: 30 }")
        out.append("    targets: [claude]")
    return "\n".join(out) + "\n"


class Waiter:
    """The proxy as a client sees it: requests written without waiting, replies read as they come."""

    def __init__(self, tmp_path: Path, servers: dict[str, dict], extra_env: dict[str, str] | None = None):
        vault = tmp_path / "vault"
        _write_manifest(vault, manifest(servers))
        env = {**os.environ, "AGENT_VAULT_DATA": str(vault), "LAZY_MCP_LOG": str(tmp_path / "audit.jsonl"),
               "NEXGEN_HOME": str(tmp_path / "home"), **(extra_env or {})}
        env.pop("LAZY_MCP_CLI", None)
        env.pop("LAZY_MCP_ONLY", None)
        self.proc = subprocess.Popen(["python3", str(LAZY_MCP)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, env=env,
                                     start_new_session=os.name == "posix")
        self.audit = tmp_path / "audit.jsonl"

    def send(self, rid: int, method: str, params: dict | None = None) -> None:
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}) + "\n")
        self.proc.stdin.flush()

    def call(self, _rid: int, _meta_tool: str, **arguments) -> None:
        """`arguments` are the meta tool's own (server, tool, arguments, confirm): hence the underscores."""
        self.send(_rid, "tools/call", {"name": _meta_tool, "arguments": arguments})

    def read(self) -> dict:
        return json.loads(self.proc.stdout.readline())

    def ask(self, _rid: int, _meta_tool: str, **arguments) -> dict:
        self.call(_rid, _meta_tool, **arguments)
        return self.read()["result"]

    def text(self, result: dict) -> str:
        return result["content"][0]["text"]

    def close(self) -> None:
        _stop_waiter(self.proc)


@pytest.fixture
def waiter(tmp_path, request):
    made: list[Waiter] = []

    def make(servers, extra_env=None):
        w = Waiter(tmp_path, servers, extra_env)
        made.append(w)
        return w

    yield make
    for w in made:
        w.close()


# ------------------------------------------------------------------ concurrency


def test_a_slow_call_does_not_hold_a_ping_or_a_call_to_another_server(waiter):
    w = waiter({
        "slow": {"code": SLOW_SERVER, "readonly": True},
        "quick": {"code": SLOW_SERVER, "readonly": True},
    })
    w.ask(1, "lazy_list")  # warm both servers so only the calls are timed
    started = time.monotonic()
    w.call(2, "lazy_call", server="slow", tool="sleep", arguments={"s": 4})
    time.sleep(0.3)  # the slow call is in flight

    w.send(3, "ping")
    ping = w.read()
    ping_after = time.monotonic() - started
    w.call(4, "lazy_call", server="quick", tool="sleep", arguments={"s": 0})
    quick = w.read()
    quick_after = time.monotonic() - started
    slow = w.read()
    slow_after = time.monotonic() - started

    assert ping["id"] == 3 and quick["id"] == 4 and slow["id"] == 2
    assert ping_after < 2 and quick_after < 2, (ping_after, quick_after)  # they did not wait for the 4-second call
    assert slow_after >= 4


def test_one_servers_calls_stay_serial(waiter):
    """Its pipe is one stream: two calls must not interleave their frames."""
    w = waiter({"one": {"code": SLOW_SERVER, "readonly": True}})
    w.ask(1, "lazy_list")
    started = time.monotonic()
    w.call(2, "lazy_call", server="one", tool="sleep", arguments={"s": 1})
    w.call(3, "lazy_call", server="one", tool="sleep", arguments={"s": 1})
    replies = {w.read()["id"] for _ in range(2)}
    assert replies == {2, 3}
    assert time.monotonic() - started >= 2


def test_replies_are_whole_lines_even_under_concurrent_load(waiter):
    w = waiter({f"s{i}": {"code": SLOW_SERVER, "readonly": True} for i in range(4)})
    w.ask(1, "lazy_list")
    for i in range(40):
        w.call(100 + i, "lazy_call", server=f"s{i % 4}", tool="sleep", arguments={"s": 0})
    by_id = {}
    for _ in range(40):
        reply = w.read()  # json.loads raises if two replies were written into one line
        # Past MAX_CONCURRENT_REQUESTS the gateway answers a structured
        # -32000 error instead of running the call: success and refusal
        # are both whole, id-correlated lines.
        ok = reply.get("result", {}).get("content", [{}])[0].get("text") == "slept"
        refused = reply.get("error", {}).get("code") == -32000
        assert ok or refused, reply
        by_id[reply["id"]] = reply
    assert set(by_id) == {100 + i for i in range(40)}
    # The first call always finds a free slot, so it must succeed.
    assert by_id[100]["result"]["content"][0]["text"] == "slept"


def test_excess_concurrent_calls_get_structured_refusals(waiter):
    """Past the concurrency cap the gateway refuses with id-correlated
    -32000 errors instead of dropping replies or breaking framing."""
    w = waiter({"s": {"code": SLOW_SERVER, "readonly": True}},
               extra_env={"LAZY_MCP_MAX_CONCURRENCY": "1"})
    w.ask(1, "lazy_list")
    w.call(2, "lazy_call", server="s", tool="sleep", arguments={"s": 5})
    time.sleep(0.5)  # the only slot is held
    for rid in (3, 4, 5):
        w.call(rid, "lazy_call", server="s", tool="sleep", arguments={"s": 0})
    refused = set()
    for _ in range(3):
        reply = w.read()
        assert reply["id"] in (3, 4, 5)
        assert reply["error"]["code"] == -32000
        refused.add(reply["id"])
    assert refused == {3, 4, 5}


def test_a_reply_is_written_only_after_its_request_gave_the_slot_back():
    """The cap counts work in flight: a client that has read a reply has finished that request,
    so the call it sends next must not be refused because of it.

    `_dispatch` released its slot in the worker's `finally`, after the handler had already
    written the line, so a call sent immediately after a reply could find the slot still taken
    and be answered -32000. That is the shape of the `assert 2 in (3, 4, 5)` failure seen in CI
    under `-n auto`: the slow call itself refused at once, then the two calls behind it refused
    once the third had taken the slot the refused one gave back.
    """
    mcp = Path(__file__).resolve().parents[2] / "agent-universal-layer" / "mcp"
    before_path = sys.path[:]
    if str(mcp) not in sys.path:
        sys.path.insert(0, str(mcp))
    import lazy_frontend

    slots = threading.BoundedSemaphore(1)
    free_when_written: list[bool] = []

    class _RecordingStdout:
        """Answers the question the client cannot: was the slot back when the line was written?"""

        def write(self, line: str) -> int:
            took = slots.acquire(blocking=False)
            free_when_written.append(took)
            if took:
                slots.release()
            return len(line)

        def flush(self) -> None:
            pass

    class _IndexOnlyWaiter:
        def index(self) -> dict:
            return {"servers": {}}

    real_stdout, real_slots = sys.stdout, lazy_frontend._SLOTS
    real_cap = lazy_frontend.MAX_CONCURRENT_REQUESTS
    sys.stdout = _RecordingStdout()
    lazy_frontend._SLOTS, lazy_frontend.MAX_CONCURRENT_REQUESTS = slots, 1
    try:
        lazy_frontend._dispatch({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "lazy_list", "arguments": {}},
        }, _IndexOnlyWaiter())
        deadline = time.monotonic() + 5
        while not free_when_written and time.monotonic() < deadline:
            time.sleep(0.01)
        assert free_when_written == [True], "the reply was written while its request still held the slot"
        assert slots.acquire(blocking=False) is True, "the slot was not given back exactly once"
    finally:
        time.sleep(0.2)  # the worker's own release runs against the slot it took, before it is swapped back
        sys.stdout = real_stdout
        sys.path[:] = before_path
        lazy_frontend._SLOTS, lazy_frontend.MAX_CONCURRENT_REQUESTS = real_slots, real_cap


# ------------------------------------------------------------------ failure causes


def test_a_server_that_dies_says_why_instead_of_tool_not_found(waiter):
    w = waiter({"source": {"code": DYING_SERVER, "readonly": True}})

    listed = json.loads(w.text(w.ask(1, "lazy_list")))
    loaded = w.ask(2, "lazy_load", server="source", tool="search")

    assert "ModuleNotFoundError: No module named 'mcp'" in listed["servers"]["source"]["error"]
    assert loaded["isError"] is True
    assert "unavailable" in w.text(loaded) and "No module named 'mcp'" in w.text(loaded)
    assert "not found on source" not in w.text(loaded)


def test_the_cause_never_carries_a_secret_the_proxy_handed_the_child(waiter):
    leaking = (
        "import os, sys\n"
        "sys.stderr.write('connecting with ' + os.environ['MY_SERVICE_TOKEN'] + ' failed\\n')\n"
        "sys.stderr.write('Authorization: Bearer abcdefghij0123456789\\n')\n"
        "sys.stderr.write('invalid token: expired\\n')\n"
        "sys.exit(1)\n"
    )
    w = waiter({"leaky": {"code": leaking, "readonly": True, "env": {"MY_SERVICE_TOKEN": "s3cr3t-value-12345"}}})

    error = json.loads(w.text(w.ask(1, "lazy_list")))["servers"]["leaky"]["error"]

    assert "s3cr3t-value-12345" not in error and "abcdefghij0123456789" not in error
    assert "[redacted]" in error
    assert "expired" in error  # the part that says what is wrong survives


# ------------------------------------------------------------------ the child environment


def test_a_child_server_does_not_inherit_the_proxys_secrets(waiter):
    w = waiter(
        {"probe": {"code": SLOW_SERVER, "readonly": True}},
        extra_env={"GITHUB_TOKEN": "ghp_x", "OPENAI_API_KEY": "sk-x", "AWS_SECRET_ACCESS_KEY": "x",
                   "MY_PASSWORD": "x", "NEXGEN_SOMETHING_TOKEN": "x", "HARMLESS_SETTING": "kept?"},
    )
    names = set(json.loads(w.text(w.ask(1, "lazy_call", server="probe", tool="env", arguments={}))))

    assert not names & {"GITHUB_TOKEN", "OPENAI_API_KEY", "AWS_SECRET_ACCESS_KEY", "MY_PASSWORD", "NEXGEN_SOMETHING_TOKEN"}
    # What a runtime needs to start at all; Windows has no HOME, its home is USERPROFILE.
    assert {"PATH", "USERPROFILE" if os.name == "nt" else "HOME"} <= names
    assert "HARMLESS_SETTING" not in names  # not on the list: a server that needs it declares it


def test_a_secret_the_manifest_entry_declares_is_passed_on_purpose(waiter):
    w = waiter(
        {"probe": {"code": SLOW_SERVER, "readonly": True, "env": {"GITHUB_TOKEN": "${GITHUB_TOKEN}"}}},
        extra_env={"GITHUB_TOKEN": "ghp_x", "OPENAI_API_KEY": "sk-x"},
    )
    names = set(json.loads(w.text(w.ask(1, "lazy_call", server="probe", tool="env", arguments={}))))
    assert "GITHUB_TOKEN" in names and "OPENAI_API_KEY" not in names


# ------------------------------------------------------------------ reads and writes are different tools


def test_lazy_call_forwards_only_what_the_manifest_declares_read_only(waiter):
    w = waiter({"mixed": {"code": SLOW_SERVER, "readonly_tools": ["sleep"]}})

    read = w.ask(1, "lazy_call", server="mixed", tool="sleep", arguments={"s": 0})
    write_via_call = w.ask(2, "lazy_call", server="mixed", tool="write", arguments={}, confirm=True)

    assert read.get("isError") is not True and w.text(read) == "slept"
    assert write_via_call["isError"] is True
    assert "lazy_mutate" in w.text(write_via_call)  # the refusal says where the call has to go
    assert "wrote" not in w.text(write_via_call)


def test_a_call_without_the_envelope_says_what_is_missing_and_what_exists(waiter):
    w = waiter({"mixed": {"code": SLOW_SERVER, "readonly_tools": ["sleep"]}})

    # The model put the tool's own arguments where the envelope goes: no server name arrived.
    bare = w.ask(1, "lazy_call", server="", tool="", arguments={"account_ids": ["a"]})
    wrong = w.ask(2, "lazy_call", server="nope", tool="sleep", arguments={})

    assert bare["isError"] is True
    assert "no server name arrived" in w.text(bare) and "arguments" in w.text(bare)
    assert "mixed" in w.text(bare)  # the servers that do exist
    assert wrong["isError"] is True and "nope" in w.text(wrong) and "mixed" in w.text(wrong)


def test_lazy_mutate_needs_the_acknowledgement_and_is_audited(waiter):
    w = waiter({"mixed": {"code": SLOW_SERVER, "readonly_tools": ["sleep"]}})

    without = w.ask(1, "lazy_mutate", server="mixed", tool="write", arguments={})
    done = w.ask(2, "lazy_mutate", server="mixed", tool="write", arguments={}, confirm=True)

    assert without["isError"] is True
    assert done.get("isError") is not True and w.text(done) == "wrote"
    log = [json.loads(line) for line in w.audit.read_text(encoding="utf-8").splitlines()]
    assert [e["action"] for e in log if e["tool"] == "write"] == ["refused", "call"]
    assert log[-1]["confirmed"] is True


def test_the_two_tools_are_annotated_so_a_cli_can_treat_them_differently(waiter):
    w = waiter({"mixed": {"code": SLOW_SERVER}})
    w.send(1, "tools/list")
    tools = {t["name"]: t["annotations"] for t in w.read()["result"]["tools"]}
    assert tools["lazy_call"]["readOnlyHint"] is True and tools["lazy_call"]["destructiveHint"] is False
    assert tools["lazy_mutate"]["readOnlyHint"] is False and tools["lazy_mutate"]["destructiveHint"] is True


# ------------------------------------------------- the arguments are checked before they are paid for

#: A server whose tool has a required argument and no tolerance for extra ones: the shape every n8n
#: tool has, and the shape the gateway used to forward blind (`workflowId: Required`).
REQUIRED_SERVER = r"""
import json, sys
TOOLS = [
  {"name": "get_workflow", "description": "reads one workflow", "inputSchema": {
     "type": "object",
     "properties": {"workflowId": {"type": "string", "description": "The workflow id"}},
     "required": ["workflowId"],
     "additionalProperties": False}},
]
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    m, rid = req.get("method"), req.get("id")
    if m in ("initialize", "notifications/initialized", "ping"):
        continue
    if m == "tools/list":
        out = {"jsonrpc": "2.0", "id": rid, "result": {"resultType": "complete", "tools": TOOLS}}
    elif m == "tools/call":
        text = "ran " + str(req["params"]["arguments"]["workflowId"])
        out = {"jsonrpc": "2.0", "id": rid, "result": {"resultType": "complete", "content": [{"type": "text", "text": text}]}}
    else:
        out = {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "nf"}}
    sys.stdout.write(json.dumps(out) + "\n")
    sys.stdout.flush()
"""


def test_a_call_that_skipped_lazy_load_is_refused_with_the_schema_it_missed(waiter):
    w = waiter({"n8n": {"code": REQUIRED_SERVER, "readonly": True}})
    w.ask(0, "lazy_list")  # the model saw the index, then guessed instead of loading

    refused = w.ask(1, "lazy_call", server="n8n", tool="get_workflow", arguments={})

    assert refused["isError"] is True
    text = w.text(refused)
    assert "missing required argument: workflowId" in text
    assert "lazy_load" in text
    assert '"required":["workflowId"]' in text  # the schema, compact, so the next call is right
    assert "ran " not in text  # the call was never forwarded


def test_an_argument_of_the_wrong_type_is_refused_too(waiter):
    w = waiter({"n8n": {"code": REQUIRED_SERVER, "readonly": True}})
    w.ask(0, "lazy_list")

    refused = w.ask(1, "lazy_mutate", server="n8n", tool="get_workflow", arguments={"workflowId": 7}, confirm=True)

    assert refused["isError"] is True
    assert "argument 'workflowId' must be string, got int" in w.text(refused)
    assert "ran " not in w.text(refused)


def test_a_refused_call_is_audited_as_refused_and_a_valid_one_still_runs(waiter):
    w = waiter({"n8n": {"code": REQUIRED_SERVER, "readonly": True}})
    w.ask(0, "lazy_list")

    w.ask(1, "lazy_call", server="n8n", tool="get_workflow", arguments={})
    done = w.ask(2, "lazy_call", server="n8n", tool="get_workflow", arguments={"workflowId": "42"})

    assert w.text(done) == "ran 42"
    log = [json.loads(line) for line in w.audit.read_text(encoding="utf-8").splitlines() if line]
    assert [(entry["tool"], entry["action"]) for entry in log] == [
        ("get_workflow", "refused"),
        ("get_workflow", "call"),
    ]


# ------------------------------------------------------------------ what a client asks before any tool


@pytest.mark.parametrize("asked, answered", [
    ("2025-06-18", "2025-06-18"),
    ("2026-07-28", "2026-07-28"),
    ("1999-01-01", "2026-07-28"),
])
def test_initialize_answers_the_asked_version_or_the_latest_supported(waiter, asked, answered):
    w = waiter({})

    w.send(1, "initialize", {"protocolVersion": asked, "capabilities": {}})
    result = w.read()["result"]

    assert result["protocolVersion"] == answered
    assert sorted(result["capabilities"]) == ["prompts", "resources", "tools"]


@pytest.mark.parametrize("method, key", [
    ("resources/list", "resources"),
    ("resources/templates/list", "resourceTemplates"),
    ("prompts/list", "prompts"),
])
def test_a_list_the_gateway_has_nothing_for_is_empty_not_an_error(waiter, method, key):
    w = waiter({})

    w.send(1, method)
    reply = w.read()

    assert "error" not in reply
    assert reply["result"][key] == []


# ------------------------------------------------------------------ messages that get no answer

# What antigravity-client puts on every request, as recorded on a real machine.
AGY_META = {"_meta": {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
    "io.modelcontextprotocol/clientInfo": {"name": "antigravity-client", "version": "v1.0.0"},
    "io.modelcontextprotocol/clientCapabilities": {"elicitation": {"form": {}, "url": {}},
                                                   "roots": {"listChanged": True}},
}}


def _everything_written(w: Waiter, messages: list[dict]) -> list[dict]:
    """Send the whole stream without waiting, close it, and return every line the gateway wrote."""
    stream = "".join(json.dumps({"jsonrpc": "2.0", **message}) + chr(10) for message in messages)
    out, _ = w.proc.communicate(stream, timeout=30)
    return [json.loads(line) for line in out.splitlines()]


def test_the_recorded_antigravity_opening_gets_two_replies_and_the_session_goes_on(waiter):
    replies = _everything_written(waiter({}), [
        {"id": 1, "method": "server/discover", "params": AGY_META},
        {"method": "notifications/roots/list_changed", "params": {}},
        {"id": 2, "method": "tools/list", "params": AGY_META},
    ])

    assert [reply["id"] for reply in replies] == [1, 2]
    assert "2026-07-28" in replies[0]["result"]["supportedVersions"]
    assert [t["name"] for t in replies[1]["result"]["tools"]] == ["lazy_list", "lazy_load", "lazy_call", "lazy_mutate"]


def test_no_well_formed_message_is_ever_answered_with_a_null_id(waiter):
    replies = _everything_written(waiter({}), [
        {"method": "notifications/initialized"},
        {"method": "notifications/cancelled", "params": {"requestId": 9}},
        {"method": "notifications/not/known"},
        {"method": "tools/list"},
        {"method": "tools/call", "params": {"name": "lazy_list", "arguments": {}}},
        {"method": "ping", "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "1999-01-01"}}},
        {"id": 4, "result": {}},
        {"id": 5, "error": {"code": -32601, "message": "the client has no such method"}},
        {"id": "a", "method": "ping"},
        {"id": 7, "method": "not/known"},
    ])

    assert [reply["id"] for reply in replies] == ["a", 7]
    assert "error" not in replies[0]
    assert replies[1]["error"]["code"] == -32601
