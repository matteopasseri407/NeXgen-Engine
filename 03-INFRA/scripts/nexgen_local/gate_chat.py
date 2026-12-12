"""The chat the gate runs for a model that declares tools: ask, run, ask again.

One job: send the person's messages to the local model with the gate's read-only tool
definitions, run every tool call the model asks for through `McpTools`, hand the results
back, and repeat until it answers in words. It speaks the OpenAI chat-completions
dialect the local server already serves, so nothing here is specific to llama.cpp.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from nexgen_local.gate_mcp import McpTools

#: How many tool rounds one turn may take before the model is asked to answer without.
MAX_ROUNDS = 4
CHAT_TIMEOUT = 3600.0
#: What a server says when the conversation does not fit the model's context window.
CONTEXT_MARKERS = ("exceeds the available context size", "maximum context length", "context length exceeded")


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


def complete(port: int, body: dict, tools: McpTools, timeout: float = CHAT_TIMEOUT) -> dict:
    """One turn with the gate's tools: the final OpenAI reply, with the tool calls already run."""
    messages = list(body.get("messages") or [])
    definitions = tools.definitions()
    for _round in range(MAX_ROUNDS):
        reply = _post(port, {**body, "messages": messages, "stream": False,
                             "tools": definitions, "tool_choice": "auto"}, timeout)
        choices = reply.get("choices") or []
        message = (choices[0].get("message") if choices else None) or {}
        calls = message.get("tool_calls") or []
        if not calls:
            return reply
        messages.append(message)
        for call in calls:
            function = call.get("function") or {}
            name = function.get("name", "")
            messages.append({"role": "tool", "tool_call_id": call.get("id") or name,
                             "content": tools.call(name, _arguments(call))})
    # Out of rounds: one last ask without tools, so the turn ends in words.
    return _post(port, {**body, "messages": messages, "stream": False, "tools": []}, timeout)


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
