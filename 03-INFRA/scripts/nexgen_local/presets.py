"""Sampling values the Unsloth documentation recommends for common model families.

One job: be the list `nexgen local add --preset` copies from. The values go INTO the person's own
declaration, where they change them; nothing reads this list at start time. Each family cites the page
the values were read from (read on 2026-12-07); a value that page does not state is left out, so
`llama-server` keeps its own default. Pages change with new releases: check the page for your model.
"""
from __future__ import annotations

_DOCS = "https://unsloth.ai/docs/models"


def _values(temperature: float, top_p: float, **more: float) -> dict[str, float]:
    return {"temperature": temperature, "top_p": top_p, **more}


PRESETS: dict[str, tuple[str, dict[str, float]]] = {
    "qwen4": (f"{_DOCS}/qwen4", _values(1.0, 0.95, top_k=20, min_p=0.0, repeat_penalty=1.0, presence_penalty=0.0)),
    "qwen4-instruct": (f"{_DOCS}/qwen4", _values(0.7, 0.8, top_k=20, min_p=0.0, repeat_penalty=1.0, presence_penalty=1.5)),
    "qwen3.5": (f"{_DOCS}/qwen3.5", _values(1.0, 0.95, top_k=20, min_p=0.0, repeat_penalty=1.0, presence_penalty=1.5)),
    "qwen3.5-coding": (f"{_DOCS}/qwen3.5", _values(0.6, 0.95, top_k=20, min_p=0.0, repeat_penalty=1.0, presence_penalty=0.0)),
    "gemma-4": (f"{_DOCS}/gemma-4", _values(1.0, 0.95, top_k=64)),
    "gpt-oss": (f"{_DOCS}/gpt-oss-how-to-run-and-fine-tune", _values(1.0, 1.0, top_k=0, min_p=0.0)),
    "glm-5": (f"{_DOCS}/tutorials/glm-5", _values(1.0, 0.95, min_p=0.01, repeat_penalty=1.0)),
    "mistral-large-4": (f"{_DOCS}/mistral-large-4", _values(1.0, 0.95, top_k=0, min_p=0.0)),
    "deepseek-v4": (f"{_DOCS}/deepseek-v4", _values(1.0, 1.0)),
    "llama-4": (f"{_DOCS}/tutorials/llama-4-how-to-run-and-fine-tune", _values(0.6, 0.9, min_p=0.01)),
}
