"""The chat the gate runs for a model that declares tools: ask, run, ask again.

One job: send the person's messages to the local model with the gate's read-only tool
definitions, run every tool call the model asks for through `McpTools`, hand the results
back, and repeat until it answers in words. A model with no shell also writes its call as
text (Qwen's `<tool_call>` block): the ones the gate offers run like any other, the rest
never reach the person (`gate_text_calls`), and the raw answer is kept in the gate's log so
the next bad answer can be read. It speaks the OpenAI chat-completions dialect the local
server already serves, so nothing here is specific to llama.cpp.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

from nexgen_core.i18n import t
from nexgen_local import gate_text_calls, slot_state
from nexgen_local.gate_mcp import McpTools

#: How many tool rounds one turn may take before the model is asked to answer without.
MAX_ROUNDS = 4
CHAT_TIMEOUT = 3600.0
#: What a server says when the conversation does not fit the model's context window.
CONTEXT_MARKERS = ("exceeds the available context size", "maximum context length", "context length exceeded")
#: What a model that answered with a call instead of words is told, once.
PLAIN_TEXT = ("No tool call is available here: answer the person in plain words only, "
              "with no tags, JSON or commands.")
#: What a person reads when the second ask also came back as a written call.
NO_ANSWER = "The model answered with a tool call instead of words: try again"
#: How much of the raw answer the gate keeps when a model writes its call as text.
LOG_CHARS = 2000
_log_lock = threading.Lock()


class ContextTooLong(Exception):
    """The server refused the request because the conversation does not fit its context window."""


def context_too_long(detail: str) -> bool:
    """Whether a server's own error says the request does not fit the context window."""
    lowered = detail.lower()
    return any(marker in lowered for marker in CONTEXT_MARKERS)


def _post(port: int, payload: dict, timeout: float) -> dict:
    """One non-streaming chat completion, as the server answered it."""
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as reply:
            return json.loads(reply.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        if context_too_long(detail):
            raise ContextTooLong(detail) from exc
        raise


def _arguments(call: dict) -> dict:
    """The call's arguments as a mapping; a model that writes broken JSON gets an empty one."""
    raw = (call.get("function") or {}).get("arguments")
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError:  # nexgen: allow reason="the tool reports the missing arguments as its own error"
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _tool_result(call: dict, tools: McpTools) -> dict:
    """One call the model asked for, as the message that hands its result back."""
    function = call.get("function") or {}
    name = function.get("name", "")
    return {"role": "tool", "tool_call_id": call.get("id") or name,
            "content": tools.call(name, _arguments(call))}


def _text_call(index: int, call: gate_text_calls.TextCall) -> dict:
    """A call written as text, shaped like one the model asked for so the conversation stays valid."""
    return {"id": f"text_call_{index}", "type": "function",
            "function": {"name": call.name, "arguments": json.dumps(call.arguments, ensure_ascii=False)}}


def _answer(reply: dict, text: str) -> dict:
    """The reply with the person's answer in place of everything the model wrote as a call."""
    choices = reply.get("choices") or [{}]
    if not isinstance(choices[0].get("message"), dict):
        choices[0]["message"] = {"role": "assistant", "content": ""}
    message = choices[0]["message"]
    message.pop("tool_calls", None)
    text = text.strip() or t(NO_ANSWER)
    if message.get("content") != text:
        message["content"] = text
        choices[0]["finish_reason"] = "stop"
    reply["choices"] = choices
    return reply


def _scanned(content: str) -> gate_text_calls.Scan:
    """The calls one answer wrote as text, with the raw answer kept in the gate's log."""
    found = gate_text_calls.scan(content)
    if found.calls or gate_text_calls.START.search(content):
        _log_raw(content)
    return found


def _log_raw(content: str) -> None:
    """Keep the raw answer in the gate's log, so the next answer written as a call can be read."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"{stamp} written tool call, raw answer:\n{content[:LOG_CHARS]}\n--- end written tool call\n"
    try:
        path = slot_state.directory() / slot_state.GATE_LOG
        path.parent.mkdir(parents=True, exist_ok=True)
        with _log_lock, path.open("a", encoding="utf-8", errors="replace") as log:
            log.write(line)
    except OSError:  # nexgen: allow reason="a log that cannot be written never costs the person the answer"
        return


def _cleaned(reply: dict) -> dict:
    """A reply nobody may read call syntax in: the words the last call carried are the answer."""
    choices = reply.get("choices") or [{}]
    message = (choices[0].get("message") if choices else None) or {}
    found = _scanned(str(message.get("content") or ""))
    return _answer(reply, gate_text_calls.person_text(found.calls) or found.reply)


def complete(port: int, body: dict, tools: McpTools, timeout: float = CHAT_TIMEOUT) -> dict:
    """One turn with the gate's tools: the final OpenAI reply, with the tool calls already run."""
    messages = list(body.get("messages") or [])
    definitions = tools.definitions()
    offered = {str((definition.get("function") or {}).get("name") or "") for definition in definitions}
    for _round in range(MAX_ROUNDS):
        reply = _post(port, {**body, "messages": messages, "stream": False,
                             "tools": definitions, "tool_choice": "auto"}, timeout)
        choices = reply.get("choices") or []
        message = (choices[0].get("message") if choices else None) or {}
        calls = message.get("tool_calls") or []
        if calls:
            messages.append(message)
            messages.extend(_tool_result(call, tools) for call in calls)
            continue
        found = _scanned(str(message.get("content") or ""))
        known = [call for call in found.calls if call.name in offered]
        unknown = [call for call in found.calls if call.name not in offered]
        if known:
            message["content"] = found.reply
            message["tool_calls"] = [_text_call(index, call) for index, call in enumerate(known, 1)]
            messages.append(message)
            messages.extend({"role": "tool", "tool_call_id": f"text_call_{index}",
                             "content": tools.call(call.name, call.arguments)}
                            for index, call in enumerate(known, 1))
            continue
        said = gate_text_calls.person_text(unknown)
        if said:
            return _answer(reply, said)
        if unknown:  # the model used words for no tool: one last ask, without tools
            if found.reply:
                messages.append({**message, "content": found.reply})
            messages.append({"role": "system", "content": PLAIN_TEXT})
            return _cleaned(_post(port, {**body, "messages": messages, "stream": False, "tools": []}, timeout))
        return _answer(reply, found.reply)
    # Out of rounds: one last ask without tools, so the turn ends in words.
    return _cleaned(_post(port, {**body, "messages": messages, "stream": False, "tools": []}, timeout))


def as_events(reply: dict) -> bytes:
    """An OpenAI reply as the SSE stream a client that asked for `stream: true` reads."""
    base = {"id": reply.get("id") or "chatcmpl-gate", "object": "chat.completion.chunk",
            "created": reply.get("created") or int(time.time()), "model": reply.get("model") or "local"}
    choices = reply.get("choices") or [{}]
    message = choices[0].get("message") or {}
    content = message.get("content") or ""
    events = [{**base, "choices": [{"index": 0, "delta": {"content": content[start:start + 160]},
                                   "finish_reason": None}]}
              for start in range(0, len(content), 160)]
    events.append({**base, "choices": [{"index": 0, "delta": {},
                                       "finish_reason": choices[0].get("finish_reason") or "stop"}]})
    return b"".join(b"data: " + json.dumps(event, ensure_ascii=False).encode("utf-8") + b"\n\n"
                   for event in events) + b"data: [DONE]\n\n"
