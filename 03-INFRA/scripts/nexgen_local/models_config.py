"""The local models this machine declares: where the file lives and what a valid one says.

One job: read `local-models.yaml` and turn it into checked `ModelSpec` rows, or say in one
sentence what is wrong. It never starts, stops or probes anything: `model_slot` does that.
A model is served by llama.cpp (`engine: llama.cpp`), by Strata or Unsloth Studio (`engine: strata`,
`engine: unsloth`, whose settings are read from those programs by `own_config`) or started and stopped
by the person's own commands.
Such an entry can be chatted with from an Orca bot too: it declares `chat`, its gate, its context and the
name its server answers to, which no program of its own would tell.

The file is per machine (what runs on a 12 GB card is not what runs on another), so it lives
beside the other per-machine config, `~/.config/nexgen/`, outside the repository and outside the
shared Vault. `NEXGEN_LOCAL_MODELS` points at another file (tests, a second profile).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import yaml

from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home

from . import llama_cpp, own_config, strata_engine, unsloth_engine

#: Hosts a health address may name: a model server is reached on this machine or not at all.
LOCAL_HOSTS = ("127.0.0.1", "localhost")
DEFAULT_START_TIMEOUT = 180
MAX_START_TIMEOUT = 900
#: The gate every request passes through: how long a model stays up without one, when the entry does not say.
DEFAULT_IDLE_MINUTES = 15
MAX_IDLE_MINUTES = 1440
#: Programs whose presence means a game owns the card: the gate never starts a model behind one.
DEFAULT_GAME_PROCESSES = ("forzahorizon6",)
#: The engines that are programs of their own, with their own settings and their own chat: no CLI gets them,
#: except OpenCode when the entry declares `chat: opencode-adapter`.
OWN_PROGRAMS = {strata_engine.ENGINE: strata_engine, unsloth_engine.ENGINE: unsloth_engine}
#: The one value of `chat`: OpenCode only carries the conversation to the model (`nexgen_core.local_chat`).
CHAT_ADAPTER = "opencode-adapter"
ALIAS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*/\S+")
#: Provider ids of online services, refused in `aliases`.
SERVICE_PROVIDERS = frozenset((
    "amazon-bedrock", "anthropic", "azure", "deepseek", "github-copilot", "google", "google-vertex", "groq",
    "minimax", "mistral", "moonshotai", "ollama-cloud", "openai", "opencode", "opencode-go", "openrouter", "xai",
    "zai",
))
#: Where the key of a Strata server is taken from by the adapter, when the entry names no variable.
STRATA_KEY_ENV = "STRATA_API_KEY"
_KEYS = {"name", "start", "stop", "health", "opencode_model", "note", "start_timeout_seconds", "vram_gb"}
#: Read only when the entry declares `chat`.
_CHAT_KEYS = {"chat", "bot", "aliases", "ctx", "model"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class ModelsConfigError(Exception):
    """The declaration is missing or wrong; `code` is the JSON error name."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class GateToolServer:
    """One stdio MCP server the gate runs for a model, behind the read-only filter.

    `allow` names the only tools the model may see and call: the filter hides every other one, so a
    server that also writes cannot be reached through it. An empty `allow` gives the model no tool.
    """

    name: str
    command: tuple[str, ...]
    allow: tuple[str, ...] = ()
    env: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class GateSpec:
    """What a model's `gate` block says: where the gate listens, how long it idles, which tools it runs,
    and whether it keeps the conversation across an idle stop (`gate_resume`, Strata only)."""

    port: int
    idle_minutes: int = DEFAULT_IDLE_MINUTES
    tools: tuple[GateToolServer, ...] = ()
    resume_chat: bool = False


@dataclass(frozen=True)
class ModelSpec:
    name: str
    start: tuple[str, ...]
    stop: tuple[str, ...] | None
    health: str
    opencode_model: str
    note: str
    start_timeout: int
    port: int = 0
    vram_gb: float | None = None
    #: Programs that mean the card is busy with a game (the file's top-level `game_processes`).
    game_processes: tuple[str, ...] = ()
    #: Set only for a model the engine knows how to serve (`llama_cpp`, `strata_engine`, `unsloth_engine`).
    engine: str = ""
    program: str = ""
    model_file: str = ""
    ctx: int | None = None
    gpu_layers: int | None = None
    preset: str = ""
    sampling: tuple[tuple[str, float], ...] = ()
    args: tuple[str, ...] = ()
    profile: str = ""
    served_model: str = ""
    #: The NAME of the variable holding the server's key, for a server that asks for one; never the key.
    api_key_env: str = ""
    #: For a model of `OWN_PROGRAMS`: where `ctx` was read, why it could not be, and what the declaration says otherwise.
    ctx_source: str = ""
    source_problem: str = ""
    drift: tuple[tuple[str, str, str], ...] = ()
    #: `CHAT_ADAPTER` or empty, and the name of the Orca bot that chats with the model through it.
    chat: str = ""
    bot: str = ""
    #: More `provider/model` ids the chat adapter answers to: those a bot in Orca already asks for.
    aliases: tuple[str, ...] = ()
    #: The gate in front of the model, when the entry declares one.
    gate: GateSpec | None = None

    @property
    def chat_ids(self) -> tuple[str, ...]:
        """Every `provider/model` a chat bot may ask this model by."""
        return (self.opencode_model, f"local/{self.name}", *self.aliases)


def models_file(home: Path | None = None) -> Path:
    """Where this machine's declaration lives."""
    override = os.environ.get("NEXGEN_LOCAL_MODELS")
    return Path(override) if override else resolve_home(home) / ".config" / "nexgen" / "local-models.yaml"


def load_models(path: Path | None = None) -> list[ModelSpec]:
    """The declared models in file order, or `ModelsConfigError` naming the first problem."""
    path = path or models_file()
    document = read_document(path)
    rows = document.get("models") if isinstance(document, dict) else None
    if not isinstance(rows, list):
        raise _invalid(t("`models` must be a list of models"))
    games = _game_processes(document)
    specs: list[ModelSpec] = []
    for index, row in enumerate(rows, 1):
        spec = _parse(row, index, games)
        if any(spec.name == seen.name for seen in specs):
            raise _invalid(t("Model '{name}' is declared twice", name=spec.name))
        specs.append(spec)
    _unique_gate_ports(specs)
    _unique_chat_ids(specs)
    return specs


def _unique_chat_ids(specs: list[ModelSpec]) -> None:
    """Two models of one bot never answer to the same id: the bot could not tell which to start."""
    owners: dict[tuple[str, str], str] = {}
    for spec in specs:
        if not spec.chat:
            continue
        bot = (spec.bot or f"Local {spec.name}").casefold()
        for wanted in spec.chat_ids:
            owner = owners.setdefault((bot, wanted), spec.name)
            if owner != spec.name:
                raise _invalid(t("Models '{first}' and '{second}' of one bot both answer to `{wanted}`",
                                 first=owner, second=spec.name, wanted=wanted))


def _unique_gate_ports(specs: list[ModelSpec]) -> None:
    """Each gate on a port of its own, and never on a model's own port: two would fight for one socket."""
    ports: dict[int, str] = {}
    for spec in specs:
        if spec.gate is None:
            continue
        port = spec.gate.port
        if port in ports:
            raise _invalid(t("Models '{first}' and '{second}' share the gate port {port}",
                             first=ports[port], second=spec.name, port=port))
        ports[port] = spec.name
        owner = next((other.name for other in specs if other.port == port), None)
        if owner is not None:
            raise _invalid(t("Model '{name}': the gate port {port} is the port of model '{owner}'",
                             name=spec.name, port=port, owner=owner))


def card_vram(path: Path | None = None) -> float | None:
    """`gpu_vram_gb` of the file: the video memory the person gives to models, when they said."""
    document = read_document(path or models_file())
    value = document.get("gpu_vram_gb") if isinstance(document, dict) else None
    return _gigabytes(value, "gpu_vram_gb")


def read_document(path: Path) -> object:
    """The file as YAML reads it, or `ModelsConfigError` when it is absent or unreadable."""
    if not path.is_file():
        raise ModelsConfigError(
            "no_models_file",
            t("No local models are declared: create {path} (an example is in docs/local-models.md)", path=path),
        )
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise _invalid(t("{path} is not valid YAML: {error}", path=path, error=(str(exc).splitlines() or ["?"])[0])) from exc


def _invalid(message: str) -> ModelsConfigError:
    return ModelsConfigError("invalid_config", message)


def _gigabytes(value: object, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value <= 10_000:
        raise _invalid(t("`{field}` must be a number of gigabytes", field=field))
    return float(value)


def _game_processes(document: object) -> tuple[str, ...]:
    """The programs that mean a game owns the card, from the file's top level; the default when absent."""
    value = document.get("game_processes", list(DEFAULT_GAME_PROCESSES)) if isinstance(document, dict) else None
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise _invalid(t("`game_processes` must be a list of program names"))
    return tuple(item.strip() for item in value)


def _parse(row: object, index: int, games: tuple[str, ...]) -> ModelSpec:
    """One declared model: served by llama.cpp when it names an `engine`, else by the person's own commands."""
    if not isinstance(row, dict):
        raise _invalid(t("Model #{index} must be a mapping with name, start, health and opencode_model", index=index))
    name = row.get("name")
    if not isinstance(name, str) or not NAME.match(name):
        raise _invalid(t("Model #{index} needs a `name` of letters, digits, dots, dashes or underscores", index=index))
    note = row.get("note", "")
    if not isinstance(note, str):
        raise _invalid(t("Model '{name}': `note` must be text", name=name))
    gate = _gate(row.get("gate"), name)
    if gate and gate.resume_chat and row.get("engine") != strata_engine.ENGINE:
        raise _invalid(t("Model '{name}': `gate.resume_chat` works only with `engine: strata`", name=name))
    row = {key: value for key, value in row.items() if key != "gate"}  # the gate is read here, not by each engine
    common = {"name": name, "note": note.strip(), "start_timeout": _timeout(row, name),
              "vram_gb": _gigabytes(row.get("vram_gb"), "vram_gb"), "gate": gate, "game_processes": games}
    return _served_by_engine(row, name, common) if "engine" in row else _own_commands(row, name, common)


def _served_by_engine(row: dict, name: str, common: dict) -> ModelSpec:
    """An entry with an `engine`: the commands and addresses follow from its fields."""
    module = OWN_PROGRAMS.get(str(row.get("engine")), llama_cpp)
    try:
        fields = module.fields(row)
    except ValueError as exc:
        raise _invalid(t("Model '{name}': {problem}", name=name, problem=exc)) from exc
    if module is not llama_cpp:
        if "start_timeout_seconds" not in row:
            common = {**common, "start_timeout": module.DEFAULT_START_TIMEOUT}
        return _run_by_its_program({**fields, **_chat(row, name)}, common)
    return ModelSpec(
        **common, **fields, start=llama_cpp.argv(name, fields), stop=None,
        health=f"http://127.0.0.1:{fields['port']}/health",
        opencode_model=f"{llama_cpp.provider_id(name)}/{fields['served_model'] or name}",
    )


def _chat(row: dict, name: str) -> dict:
    """The `chat`, `bot` and `aliases` fields of an entry."""
    chat, bot = row.get("chat", ""), row.get("bot", "")
    if chat not in ("", CHAT_ADAPTER):
        raise _invalid(t("Model '{name}': `chat` can only be `{value}`", name=name, value=CHAT_ADAPTER))
    if not isinstance(bot, str):
        raise _invalid(t("Model '{name}': `bot` must be the name of the bot, as text", name=name))
    return {"chat": chat, "bot": bot.strip(), "aliases": _aliases(row, name)}


def _aliases(row: dict, name: str) -> tuple[str, ...]:
    """Ids of its own only: under a service's provider id, that service's models would sit beside the local one."""
    value = row.get("aliases", [])
    if not isinstance(value, list) or not all(
            isinstance(item, str) and ALIAS.fullmatch(item) and item.split("/")[0] not in SERVICE_PROVIDERS
            for item in value):
        raise _invalid(t("Model '{name}': `aliases` must be a list of `provider/model` ids that name no online service",
                         name=name))
    return tuple(value)


def _run_by_its_program(declared: dict, common: dict) -> ModelSpec:
    """A Strata or Unsloth entry: context (and Strata's port and model name) as the program has them now."""
    strata = declared["engine"] == strata_engine.ENGINE
    try:
        source = own_config.strata(declared["profile"]) if strata else own_config.unsloth(declared["served_model"])
        problem = ""
    except own_config.SourceError as exc:
        source, problem = None, f"{common['name']}: {exc}"
    actual = {"ctx": source and source.ctx, "port": source and source.port, "served_model": source and source.model}
    drift = tuple(
        (label, str(declared[key]), str(actual[key])) for key, label in
        (("ctx", "ctx"), ("port", "port"), ("served_model", "model"))
        if declared.get(key) and actual[key] and declared[key] != actual[key])
    fields = {**declared, **{key: value for key, value in actual.items() if value}}
    fields["ctx"] = actual["ctx"]  # a declared context is never shown as the real one
    fields["port"] = fields["port"] or (strata_engine if strata else unsloth_engine).DEFAULT_PORT
    if strata:
        start, stop = strata_engine.commands(fields, common["start_timeout"])
        path = "/health"
    else:
        start, stop = unsloth_engine.server_command(fields["program"], fields["port"]), None
        path = "/api/health"
    opencode_model = ""
    if fields["chat"]:
        fields["api_key_env"] = fields["api_key_env"] or STRATA_KEY_ENV
        opencode_model = f"{llama_cpp.provider_id(common['name'])}/{fields['served_model'] or common['name']}"
    return ModelSpec(
        **common, **fields, start=start, stop=stop, health=f"http://127.0.0.1:{fields['port']}{path}",
        opencode_model=opencode_model, ctx_source=source.origin if source else "", source_problem=problem,
        drift=drift, sampling=source.sampling if source else (),
    )


def _own_commands(row: dict, name: str, common: dict) -> ModelSpec:
    """An entry with the person's own start and stop commands, checked field by field."""
    unknown = sorted(set(row) - _KEYS - (_CHAT_KEYS if row.get("chat") else set()))
    if unknown:
        raise _invalid(t("Model '{name}' has unknown fields: {fields}", name=name, fields=", ".join(map(str, unknown))))
    start = _argv(row.get("start"), name, "start", required=True)
    stop = _argv(row.get("stop"), name, "stop", required=False)
    opencode_model = row.get("opencode_model")
    if not isinstance(opencode_model, str) or not opencode_model.strip():
        raise _invalid(t("Model '{name}' needs an `opencode_model` (the name OpenCode calls it by)", name=name))
    health = _health(row.get("health"), name)
    opencode_model = opencode_model.strip()
    chat = _own_chat(row, name, opencode_model, common["gate"]) if row.get("chat") else {}
    return ModelSpec(
        **common, **chat, start=start, stop=stop, health=health, port=urlparse(health).port or 0,
        opencode_model=opencode_model,
    )


def _own_chat(row: dict, name: str, opencode_model: str, gate: GateSpec | None) -> dict:
    """The chat fields of an entry with the person's own commands: no program of its own tells them."""
    fields = _chat(row, name)
    if gate is None:
        raise _invalid(t("Model '{name}': `chat` needs a `gate`, which starts the model when the bot is asked", name=name))
    served, ctx = row.get("model"), row.get("ctx")
    if not isinstance(served, str) or not served.strip():
        raise _invalid(t("Model '{name}': `chat` needs `model`, the name its server answers to", name=name))
    if isinstance(ctx, bool) or not isinstance(ctx, int) or not 128 <= ctx <= 4_000_000:
        raise _invalid(t("Model '{name}': `chat` needs `ctx`, the context in tokens, from 128 to {max}",
                         name=name, max=4_000_000))
    if not ALIAS.fullmatch(opencode_model) or opencode_model.split("/")[0] in SERVICE_PROVIDERS:
        raise _invalid(t("Model '{name}': with `chat`, `opencode_model` must be a `provider/model` id that names no "
                         "online service", name=name))
    return {**fields, "served_model": served.strip(), "ctx": ctx, "ctx_source": str(models_file().name)}


def _argv(value: object, name: str, field: str, *, required: bool) -> tuple[str, ...] | None:
    """A command as a list of arguments; a single string is refused, because it would need a shell."""
    if value is None and not required:
        return None
    if not isinstance(value, list) or not value or not all(isinstance(item, str) and item for item in value):
        raise _invalid(t("Model '{name}': `{field}` must be a list of arguments, not a single string", name=name, field=field))
    return tuple(value)


def _health(value: object, name: str) -> str:
    """The address to ask whether the model answers: http on this machine only."""
    parsed = urlparse(value) if isinstance(value, str) else None
    if parsed is None or parsed.scheme != "http":
        raise _invalid(t("Model '{name}': `health` must be an http address, like http://127.0.0.1:8080/v1/models", name=name))
    if parsed.hostname not in LOCAL_HOSTS:
        raise _invalid(t("Model '{name}': `health` must point to this machine (127.0.0.1 or localhost)", name=name))
    try:
        port = parsed.port
    except ValueError:
        port = None
    if port is None:
        raise _invalid(t("Model '{name}': `health` needs a port, like http://127.0.0.1:8080/v1/models", name=name))
    return str(value)


def _timeout(row: dict, name: str) -> int:
    value = row.get("start_timeout_seconds", DEFAULT_START_TIMEOUT)
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_START_TIMEOUT:
        raise _invalid(t("Model '{name}': `start_timeout_seconds` must be a whole number from 1 to {max}", name=name, max=MAX_START_TIMEOUT))
    return value


#: The fields of a `gate` block, and of one of its tool servers.
_GATE_KEYS = {"port", "idle_minutes", "tools", "resume_chat"}
_GATE_TOOL_KEYS = {"name", "command", "allow", "env"}


def _gate(value: object, name: str) -> GateSpec | None:
    """The checked `gate` block of one model, or None when the entry declares none."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise _invalid(t("Model '{name}': `gate` must be a mapping with at least a `port`", name=name))
    unknown = sorted(set(value) - _GATE_KEYS)
    if unknown:
        raise _invalid(t("Model '{name}': unknown gate fields: {fields}", name=name, fields=", ".join(map(str, unknown))))
    port = value.get("port")
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise _invalid(t("Model '{name}': `gate.port` must be a whole number from 1 to 65535", name=name))
    idle = value.get("idle_minutes", DEFAULT_IDLE_MINUTES)
    if isinstance(idle, bool) or not isinstance(idle, int) or not 1 <= idle <= MAX_IDLE_MINUTES:
        raise _invalid(t("Model '{name}': `gate.idle_minutes` must be a whole number from 1 to {max}",
                         name=name, max=MAX_IDLE_MINUTES))
    resume = value.get("resume_chat", False)
    if not isinstance(resume, bool):
        raise _invalid(t("Model '{name}': `gate.resume_chat` must be true or false", name=name))
    return GateSpec(port=port, idle_minutes=idle, tools=_gate_tools(value.get("tools", []), name), resume_chat=resume)


def _gate_tools(value: object, name: str) -> tuple[GateToolServer, ...]:
    """The stdio MCP servers of a gate, each with the only tools it may show."""
    if not isinstance(value, list):
        raise _invalid(t("Model '{name}': `gate.tools` must be a list of MCP servers", name=name))
    servers: list[GateToolServer] = []
    for index, row in enumerate(value, 1):
        if not isinstance(row, dict):
            raise _invalid(t("Model '{name}': gate tool #{index} must be a mapping", name=name, index=index))
        unknown = sorted(set(row) - _GATE_TOOL_KEYS)
        if unknown:
            raise _invalid(t("Model '{name}': unknown gate tool fields: {fields}", name=name, fields=", ".join(map(str, unknown))))
        server = row.get("name")
        if not isinstance(server, str) or not NAME.match(server):
            raise _invalid(t("Model '{name}': gate tool #{index} needs a `name` of letters, digits, dots, dashes or underscores",
                             name=name, index=index))
        if any(seen.name == server for seen in servers):
            raise _invalid(t("Model '{name}': gate tool server '{server}' is declared twice", name=name, server=server))
        command = _argv(row.get("command"), name, f"gate.tools[{server}].command", required=True)
        allow = row.get("allow", [])
        if not isinstance(allow, list) or not all(isinstance(item, str) and item for item in allow):
            raise _invalid(t("Model '{name}': `allow` of gate tool server '{server}' must be a list of tool names",
                             name=name, server=server))
        env = row.get("env", {})
        if not isinstance(env, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items()):
            raise _invalid(t("Model '{name}': `env` of gate tool server '{server}' must map names to text values",
                             name=name, server=server))
        servers.append(GateToolServer(name=server, command=command or (), allow=tuple(allow),
                                      env=tuple(sorted(env.items()))))
    return tuple(servers)
