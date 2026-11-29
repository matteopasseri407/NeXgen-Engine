"""The environment variable that tells `agy` when to compact its own conversation.

One job: say which value the gateway must carry so `agy` compacts before the model
window fills, say whether a value is one `agy` understands, and read back what the
gateway's environment file carries today.

Why the engine owns this and a person does not: the `google-antigravity-cli` plugin
declares `ownsNativeCompaction: true`, and OpenClaw takes that declaration at its
word. No summarizer runs for those sessions and no ceiling is applied. `agy` does
compact, but only when it is told at which point, and no release of the plugin
passes the instruction. Left unset the conversation grows until the provider
refuses it: 1.138.469 input tokens against a 1.000.000 window on 2026-11-29, which
the gateway reported as a timeout because it classified the raw command output by
keyword instead of reading the provider's error.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from nexgen_core.openclaw.terms import local_agy_backend

#: The variable `agy` reads, spelled once and imported everywhere it is needed.
ENV_KEY = "AGY_CLI_AUTO_COMPACT_OVERRIDE"

#: A share of the model's window, not a token count: the configuration chooses the
#: model, and one fixed count is right for a million-token window and wrong for the
#: next. 80% leaves about 200.000 tokens of headroom, which is what a burst of tool
#: results needs before the request leaves.
DEFAULT_VALUE = "80%"


def needed(config: dict[str, Any]) -> bool:
    """Whether this file drives the local `agy` CLI at all."""
    return local_agy_backend(config) is not None


def environment(config: dict[str, Any]) -> dict[str, str]:
    """The variables this file needs in the gateway's environment, and none else.

    A derived setting, not a secret: it is a constant, so it never comes from the
    store and is safe to write on every run.
    """
    return {ENV_KEY: DEFAULT_VALUE} if needed(config) else {}


def valid(value: str | None) -> bool:
    """Whether `agy` accepts this override: a share, a token count, or K/M shorthand.

    `agy` documents all three forms (`80%`, `700000`, `800K`, `0.5M`). Anything else
    is a value it ignores, which is the state this check exists to make visible.
    """
    text = (value or "").strip().strip('"').strip()
    if not text:
        return False
    if text.endswith("%"):
        return _positive(text[:-1]) and float(text[:-1]) <= 100
    if text[-1:].upper() in {"K", "M"}:
        return _positive(text[:-1])
    return _positive(text)


def _positive(text: str) -> bool:
    try:
        return float(text) > 0
    except ValueError:  # nexgen: allow reason="a value that is not a number is simply not one agy accepts, and the doctor reports it as such"
        return False


def read(env_file: Path) -> str | None:
    """The value the gateway's environment file carries, if it carries one."""
    try:
        content = env_file.read_text(encoding="utf-8")
    except OSError:  # nexgen: allow reason="no environment file yet means nothing wrote it, and the doctor says so"
        return None
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        if key.strip() == ENV_KEY:
            return value.strip().strip('"') or None
    return None
