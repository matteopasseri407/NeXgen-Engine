"""Read what a model command printed: the answer and, when the provider says it, the tokens spent.

One job: unwrap the two common JSON envelopes (a `result` string, as `claude -p --output-format
json` prints, or OpenAI-style `choices`) and leave any other output exactly as it is.
"""
from __future__ import annotations

import json


def spent(sent: int | None = None, received: int | None = None) -> dict:
    """One model call for the diary; None means the provider did not say."""
    return {"calls": 1, "input_tokens": sent, "output_tokens": received}


def total(records: list[dict | None]) -> dict | None:
    """The calls of one pass added up; a token figure nobody reported stays None."""
    made = [record for record in records if record]
    if not made:
        return None
    sums = {key: [record[key] for record in made if record[key] is not None]
            for key in ("input_tokens", "output_tokens")}
    return {"calls": len(made), **{key: sum(values) if values else None for key, values in sums.items()}}


def read(reply: str) -> tuple[str, dict]:
    """The answer text and the call record."""
    try:
        data = json.loads(reply)
    except ValueError:  # nexgen: allow reason="not an envelope: the caller parses the text and reports a bad reply"
        return reply, spent()
    if not isinstance(data, dict):
        return reply, spent()
    text = data.get("result")
    choices = data.get("choices")
    if not isinstance(text, str) and isinstance(choices, list) and choices:
        text = ((choices[0] or {}).get("message") or {}).get("content")
    if not isinstance(text, str):
        return reply, spent()
    usage = data.get("usage") or {}
    sent = [usage[key] for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
                                   "prompt_tokens") if isinstance(usage.get(key), int)]
    received = usage.get("output_tokens", usage.get("completion_tokens"))
    return text, spent(sum(sent) if sent else None, received if isinstance(received, int) else None)
