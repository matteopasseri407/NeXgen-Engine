"""The declared llama.cpp models as local providers in the CLIs that accept one.

One job: say what each CLI's file should hold for the models this machine declares with
an `engine`, and which CLIs get nothing and why. The dialect writers (`opencode`, `codex`) call
it; they own the files. Two rules: only entries named `nexgen-local-*` are ever touched, and a default
model or provider is never set: a local model is used when a person or a bot asks for it by name.
A Strata or Unsloth model gets no provider: it is talked to through that program's own chat, and a
provider an earlier engine wrote for one is taken out. The exception is declared per model, `chat:
opencode-adapter`: OpenCode (V2 only, never Codex) then gets a provider that carries the context and the
sampling read from the program, the NAME of the variable holding the server's key and a `{file:...}`
reference to the private file with its value (`key_files`), never the value. Such a model is also
declared to OpenCode as having no tools of its own: a Strata model's tools run on the Strata server
(`"strata_mcp": true` in the body), and a local model offered tool definitions it cannot run writes the
call out as text.

A model started by the person's own commands that declares `chat` is reached the same way, but only from its
bot's folder (`local_chat`): no CLI's global file gets a provider for it.

A machine that declares no such model, and carries no such entry, gets no change at all.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from nexgen_core import key_files
from nexgen_core.i18n import t
from nexgen_local import llama_cpp, strata_engine
from nexgen_local.models_config import OWN_PROGRAMS, ModelsConfigError, ModelSpec, load_models, models_file

#: Codex 0.174 sends about 24,000 tokens before the first word of the person (measured 2026-12-07).
CODEX_MIN_CONTEXT = 25_000


def _engine_models(home: Path | None) -> list[ModelSpec] | None:
    path = models_file(home)
    if not path.is_file():
        return []
    try:
        return [spec for spec in load_models(path) if spec.engine or spec.chat]
    except ModelsConfigError:  # nexgen: allow reason="the doctor reports a broken declaration; the CLI files are left as they are"
        return None


def declared(home: Path | None) -> list[ModelSpec] | None:
    """The models a CLI gets a provider for; None when the file is broken, so nothing is touched."""
    specs = _engine_models(home)
    return None if specs is None else [spec for spec in specs if spec.engine not in OWN_PROGRAMS or spec.chat]


def _chat_only(spec: ModelSpec) -> bool:
    """A model no CLI talks to on its own: a program with its chat, or commands of the person's with the adapter."""
    return spec.engine in OWN_PROGRAMS or not spec.engine


def _own_program_lines(specs: list[ModelSpec]) -> list[str]:
    """The context each Strata or Unsloth model really runs with, and why no CLI is given it."""
    if not specs:
        return []
    lines = [
        spec.source_problem or t("{name} ({engine}): context {ctx} tokens, from {source}",
                                 name=spec.name, engine=spec.engine or t("own commands"),
                                 ctx=spec.ctx, source=spec.ctx_source)
        for spec in specs
    ]
    alone = [spec.name for spec in specs if not spec.chat]
    if alone:
        lines.append(t("{names}: no CLI gets a provider; talk to them in Strata or Unsloth Studio", names=", ".join(alone)))
    adapted = [spec.opencode_model for spec in specs if spec.chat]
    if adapted:
        lines.append(t("{names}: OpenCode only carries the chat (adapter, tools off, never the default); Codex gets none",
                       names=", ".join(adapted)))
    return lines


def opencode_entry(spec: ModelSpec, v2: bool) -> dict[str, Any]:
    model: dict[str, Any] = {"name": spec.name}
    served = spec.served_model or spec.name
    if spec.ctx:
        model["limit"] = {"context": spec.ctx, "output": min(8192, spec.ctx // 4)}
    # A gated model is asked at the gate's port: the gate starts it, stops it when idle, and runs its tools.
    address = {"baseURL": llama_cpp.base_url(spec.gate.port if spec.gate else spec.port)}
    if v2:
        package = {"package": "@opencode/ai/providers/openai-compatible", "settings": address}
    else:
        package = {"npm": "@ai-sdk/openai-compatible", "options": address}
    if spec.chat:  # a program of its own: its saved sampling, its key's variable and the private file holding it
        if spec.api_key_env:  # a server started by the person's own commands asks for none
            package["env"] = [spec.api_key_env]
        if v2 and spec.api_key_env:  # Orca starts a bot's OpenCode without the deposit's variables: the file is how the key gets there
            address["apiKey"] = key_files.reference(spec.api_key_env)
        body = dict(spec.sampling)
        if spec.engine == strata_engine.ENGINE:
            # The Strata server offers its own MCP tools (web, Vault, the read-only catalog) only to a request that
            # asks: this field is how this bot gets them.
            body["strata_mcp"] = True
        if body:
            model["body"] = body
        if v2:
            # Its tools run on the server, so OpenCode offers none: a local model shown tool definitions it cannot
            # run writes the call out as text, and the person reads a command where the answer should be.
            model["capabilities"] = {"tools": False}
    elif spec.gate and spec.gate.tools and v2:
        # The gate runs the tools itself: OpenCode must not offer its own on top of them.
        model["capabilities"] = {"tools": False}
    return {"name": f"{spec.name} ({spec.engine or 'own commands'}, this computer)", **package, "models": {served: model}}


def _others(table: Any) -> dict:
    """Every entry the engine does not own."""
    return {key: value for key, value in dict(table).items() if not str(key).startswith(llama_cpp.PROVIDER_PREFIX)}


def opencode_change(existing: dict[str, Any], specs: list[ModelSpec] | None, v2: bool) -> tuple[str, dict] | None:
    """(top-level key, new value) when the OpenCode config must change, else None."""
    key = "providers" if v2 else "provider"
    current = existing.get(key, {})
    if specs is None or not isinstance(current, dict):
        return None
    wanted = {llama_cpp.provider_id(spec.name): opencode_entry(spec, v2) for spec in specs
              if spec.engine and (v2 or not spec.chat)}
    merged = {**_others(current), **wanted}
    return None if merged == current else (key, merged)


def codex_entries(specs: list[ModelSpec]) -> dict[str, dict[str, str]]:
    """The `[model_providers.*]` tables of Codex's file for these models."""
    return {
        llama_cpp.provider_id(spec.name): {
            "name": f"{spec.name} ({spec.engine}, this computer)",
            "base_url": llama_cpp.base_url(spec.port), "wire_api": "responses",
        }
        for spec in specs if not _chat_only(spec)
    }


def without_ours(document: dict) -> dict:
    """A parsed Codex file without the engine's local providers, for the nothing-else-changed check."""
    rest = {key: value for key, value in document.items() if key != "model_providers"}
    providers = _others(document.get("model_providers", {}))
    return {**rest, "model_providers": providers} if providers else rest


def coverage(home: Path | None = None) -> list[str]:
    """One line per CLI: whether it gets the local models, for `nexgen plan`. Empty with none declared."""
    own = _own_program_lines([spec for spec in _engine_models(home) or [] if _chat_only(spec)])
    specs = [spec for spec in declared(home) or [] if not _chat_only(spec)]
    if not specs:
        return own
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
    return own + lines
