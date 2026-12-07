"""The declared llama.cpp and Strata models as local providers in the CLIs that accept one.

One job: say what each CLI's file should hold for the models this machine declares with
an `engine`, and which CLIs get nothing and why. The dialect writers (`opencode`, `codex`) call
it; they own the files. Two rules: only entries named `nexgen-local-*` are ever touched, and a default
model or provider is never set: a local model is used when a person or a bot asks for it by name.

A machine that declares no model with an `engine`, and carries no such entry, gets no change at all.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from nexgen_core.i18n import t
from nexgen_local import llama_cpp
from nexgen_local.models_config import ModelsConfigError, ModelSpec, load_models, models_file

#: Codex 0.174 sends about 24,000 tokens before the first word of the person (measured 2026-12-07).
CODEX_MIN_CONTEXT = 25_000


def declared(home: Path | None) -> list[ModelSpec] | None:
    """The llama.cpp and Strata models of this machine; None when the file is broken, so nothing is touched."""
    path = models_file(home)
    if not path.is_file():
        return []
    try:
        return [spec for spec in load_models(path) if spec.engine]
    except ModelsConfigError:  # nexgen: allow reason="the doctor reports a broken declaration; the CLI files are left as they are"
        return None


def _opencode_entry(spec: ModelSpec, v2: bool) -> dict[str, Any]:
    model: dict[str, Any] = {"name": spec.name}
    served = spec.served_model or spec.name
    if spec.ctx:
        model["limit"] = {"context": spec.ctx, "output": min(8192, spec.ctx // 4)}
    address = {"baseURL": llama_cpp.base_url(spec.port)}
    if spec.api_key_env:
        address["apiKey"] = f"{{env:{spec.api_key_env}}}"
    if v2:
        package = {"package": "@opencode/ai/providers/openai-compatible", "settings": address}
    else:
        package = {"npm": "@ai-sdk/openai-compatible", "options": address}
    return {"name": f"{spec.name} ({spec.engine}, this computer)", **package, "models": {served: model}}


def _others(table: Any) -> dict:
    """Every entry the engine does not own."""
    return {key: value for key, value in dict(table).items() if not str(key).startswith(llama_cpp.PROVIDER_PREFIX)}


def opencode_change(existing: dict[str, Any], specs: list[ModelSpec] | None, v2: bool) -> tuple[str, dict] | None:
    """(top-level key, new value) when the OpenCode config must change, else None."""
    key = "providers" if v2 else "provider"
    current = existing.get(key, {})
    if specs is None or not isinstance(current, dict):
        return None
    wanted = {llama_cpp.provider_id(spec.name): _opencode_entry(spec, v2) for spec in specs}
    merged = {**_others(current), **wanted}
    return None if merged == current else (key, merged)


def codex_entries(specs: list[ModelSpec]) -> dict[str, dict[str, str]]:
    """The `[model_providers.*]` tables of Codex's file for these models."""
    return {
        llama_cpp.provider_id(spec.name): {
            "name": f"{spec.name} ({spec.engine}, this computer)",
            "base_url": llama_cpp.base_url(spec.port), "wire_api": "responses",
            **({"env_key": spec.api_key_env} if spec.api_key_env else {}),
        }
        for spec in specs
    }


def without_ours(document: dict) -> dict:
    """A parsed Codex file without the engine's local providers, for the nothing-else-changed check."""
    rest = {key: value for key, value in document.items() if key != "model_providers"}
    providers = _others(document.get("model_providers", {}))
    return {**rest, "model_providers": providers} if providers else rest


def coverage(home: Path | None = None) -> list[str]:
    """One line per CLI: whether it gets the local models, for `nexgen plan`. Empty with none declared."""
    specs = declared(home)
    if not specs:
        return []
    names = ", ".join(spec.opencode_model for spec in specs)
    lines = [
        t("opencode: yes, one local provider per model ({names}), never the default", names=names),
        t("codex: yes, one provider per model, never the default; choose it with "
          "`codex -c model_provider=nexgen-local-<name> -m <name>`"),
    ]
    small = [spec.name for spec in specs if spec.ctx and spec.ctx < CODEX_MIN_CONTEXT]
    if small:
        lines.append(t("codex: {names} have a context below {tokens} tokens, too small for Codex's own instructions",
                       names=", ".join(small), tokens=CODEX_MIN_CONTEXT))
    lines += [
        t("claude, claude-desktop: no, they speak Anthropic's API, and pointing them elsewhere replaces their own models"),
        t("antigravity: no, it has no setting for another model server"),
        t("openclaw, dsh: no, the engine writes no provider there"),
    ]
    return lines
