"""The module catalog: what the engine is made of, and its per-machine state.

Modules come from two places. The engine ships its own in ``modules.yaml``.
Anything else declares itself: a repository carrying ``nexgen-module.yaml`` at
its root is a module, and a machine picks it up by listing its path. That is
what makes the engine a host rather than a fixed set -- adding a module never
means editing the engine.

The engine is a set of named modules (``modules.yaml``, shipped with the
engine): memory, connectors, services, features. Each module can run on this
machine (local), on a VPS the user owns (remote), or not at all (absent).
This module owns the catalog contract and the honest derivation of what a
machine actually has: a module is active only when its env gates are set,
and its backend location comes from the per-machine state file
(``modules.state.yaml``) written by the installer.

Nothing here activates or installs anything. It is inventory and judgment,
the same split as the rest of the layer.
"""
from __future__ import annotations

import os
import socket
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import yaml

from nexgen_core.files import atomic_write_text
from nexgen_core.config import ConfigError, _load_yaml
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_vault_data

from nexgen_core.module_models import (
    MODULE_KINDS, MODULE_STATES, SCHEMA_VERSIONS, STATE_SCHEMA_VERSIONS,
    MODULE_MANIFEST, MODULE_SCOPES, RUNTIME_HOOKS as RUNTIME_HOOKS, UPSTREAM_KINDS as UPSTREAM_KINDS, UPSTREAM_COMPARE as UPSTREAM_COMPARE,
    BUILD_COMPARE_RE as BUILD_COMPARE_RE, UPSTREAM_LATEST_SOURCES as UPSTREAM_LATEST_SOURCES, _UPSTREAM_KEYS as _UPSTREAM_KEYS, _PROVIDES_KEYS as _PROVIDES_KEYS,
    _REQUIRES_KEYS as _REQUIRES_KEYS, ModuleProvides, ModuleRequires, ModuleUpstream, _str_tuple as _str_tuple,
    _stays_inside as _stays_inside, _parse_upstream, _parse_provides, _parse_requires,
)


@dataclass(frozen=True)
class ModuleDef:
    id: str
    label: str
    kind: str
    states: tuple[str, ...]
    env_gates: tuple[str, ...] = ()
    mcp_servers: tuple[str, ...] = ()
    stack: str | None = None
    depends_on: tuple[str, ...] = ()
    source: str | None = None
    scope: str = "shared"
    # A command that proves the module actually works, beyond its declared
    # requirements being present. Run by the doctor, never by the guard: a
    # timer must not execute module-supplied code unattended.
    health: str = ""
    provides: ModuleProvides = field(default_factory=ModuleProvides)
    requires: ModuleRequires = field(default_factory=ModuleRequires)
    #: The third-party components inside it, watched upstream like skills and MCP servers.
    upstream: tuple[ModuleUpstream, ...] = ()

    def supports(self, state: str) -> bool:
        return state in self.states

    @property
    def source_path(self) -> Path | None:
        """Where the module's own files live, with ~ expanded."""
        return Path(os.path.expanduser(self.source)) if self.source else None


@dataclass(frozen=True)
class ModuleState:
    """One module as it stands on this machine."""

    module: ModuleDef
    state: str  # absent | local | remote
    source: str  # where the verdict comes from: state-file | env-gates | default
    note: str = ""
    # What the state file declared, when it declared anything. A module
    # declared local/remote but demoted for missing env gates is almost
    # certainly a transient environment (timer without tokens, new shell),
    # not a removal decision: the installer must tell those apart.
    declared: str | None = None


def _catalog_path(engine_root: Path) -> Path:
    return Path(engine_root) / "agent-universal-layer" / "modules" / "modules.yaml"


def _state_file_path(vault_data: Path) -> Path:
    return Path(vault_data) / "03-INFRA" / "agent-universal-layer" / "modules.state.yaml"


def _module_from_spec(
    mid: str,
    spec: Any,
    path: Path,
    default_source: Path | None = None,
    default_scope: str = "shared",
) -> ModuleDef:
    """One catalog entry, validated. Shared by the engine catalog and by the
    self-describing manifest a module repository carries."""
    if not isinstance(spec, dict):
        raise ConfigError(f"{path}: module '{mid}' is invalid")
    kind = str(spec.get("kind", "")).strip()
    if kind not in MODULE_KINDS:
        raise ConfigError(f"{path}: module '{mid}' has unknown kind '{kind}'")
    states = tuple(str(s) for s in spec.get("states", []))
    unknown_states = [s for s in states if s not in MODULE_STATES]
    if unknown_states:
        raise ConfigError(f"{path}: module '{mid}' declares unknown states {unknown_states}")
    depends = tuple(str(d) for d in spec.get("depends_on", []))
    if mid in depends:
        raise ConfigError(f"{path}: module '{mid}' depends on itself")
    health = str(spec.get("health") or "")
    scope = str(spec.get("scope", default_scope))
    if scope not in MODULE_SCOPES:
        raise ConfigError(f"{path}: module '{mid}' has unknown scope '{scope}'; expected one of {list(MODULE_SCOPES)}")
    source = spec.get("source")
    return ModuleDef(
        id=mid,
        label=str(spec.get("label", mid)),
        kind=kind,
        states=states,
        env_gates=tuple(str(e) for e in spec.get("env_gates", [])),
        mcp_servers=tuple(str(s) for s in spec.get("mcp_servers", [])),
        stack=spec.get("stack") or None,
        depends_on=depends,
        # A repository that declares itself is its own source: repeating the
        # path inside the file it ships would just be a way to get it wrong.
        source=str(source) if source else (str(default_source) if default_source else None),
        scope=scope,
        health=health,
        provides=_parse_provides(spec.get("provides"), path, mid),
        requires=_parse_requires(spec.get("requires"), path, mid),
        upstream=_parse_upstream(spec.get("upstream"), path, mid),
    )


def load_external_module(repo: Path | str) -> ModuleDef:
    """The module a repository declares about itself.

    The manifest holds exactly one module: a repository is a module, not a
    catalog. Its source defaults to the repository itself.
    """
    root = Path(os.path.expanduser(str(repo)))
    path = root / MODULE_MANIFEST
    if not path.is_file():
        raise ConfigError(f"{root}: no {MODULE_MANIFEST}; this directory does not declare a module")
    raw = _load_yaml(path, "Module manifest")
    version = raw.get("schema_version", 1)
    if version not in SCHEMA_VERSIONS:
        raise ConfigError(f"{path}: unsupported schema_version {version!r}; this engine knows {list(SCHEMA_VERSIONS)}")
    modules_raw = raw.get("modules", {})
    if not isinstance(modules_raw, dict) or len(modules_raw) != 1:
        raise ConfigError(f"{path}: must declare exactly one module under 'modules'")
    mid, spec = next(iter(modules_raw.items()))
    # A repository that ships on one machine is host-scoped unless it says
    # otherwise: forgetting to declare must not switch a module on elsewhere.
    return _module_from_spec(str(mid), spec, path, default_source=root, default_scope="host")


def load_catalog(engine_root: Path, external: Sequence[str | Path] = ()) -> dict[str, ModuleDef]:
    """Load and validate the canonical catalog. A broken catalog is a
    contract error: modules are named vocabulary, and a typo there would
    silently derail every per-machine state file."""
    path = _catalog_path(engine_root)
    raw = _load_yaml(path, "Modules catalog")
    version = raw.get("schema_version", 1)
    if version not in SCHEMA_VERSIONS:
        # Silently ignoring a newer catalog would drop whole fields on the
        # floor, which is the failure this contract exists to prevent.
        raise ConfigError(f"{path}: unsupported schema_version {version!r}; this engine knows {list(SCHEMA_VERSIONS)}")
    modules_raw = raw.get("modules", {})
    if not isinstance(modules_raw, dict):
        raise ConfigError(f"{path}: 'modules' must be a map")
    return _load_spec(path, modules_raw, external)


def _load_spec(
    path: Path, modules_raw: dict, external: Sequence[str | Path] = ()
) -> dict[str, ModuleDef]:
    """Build the catalog from an already loaded ``modules:`` map."""
    modules: dict[str, ModuleDef] = {}
    for mid, spec in modules_raw.items():
        modules[mid] = _module_from_spec(str(mid), spec, path)

    for repo in external:
        module = load_external_module(repo)
        if module.id in modules:
            raise ConfigError(f"{repo}: module '{module.id}' collides with one the engine already ships")
        if module.stack and not module.provides.compose_file:
            from nexgen_core.stack.services import by_name

            if by_name(module.stack) is None:
                raise ConfigError(
                    f"{repo}: module '{module.id}' declares stack '{module.stack}', which the engine "
                    f"does not ship. Ship it with 'provides.compose_file' or drop the field: naming a "
                    f"stack nobody knows would just be silence."
                )
        modules[module.id] = module

    for mid, module in modules.items():
        for dep in module.depends_on:
            if dep not in modules:
                raise ConfigError(f"{path}: module '{mid}' depends on unknown module '{dep}'")
    return modules


def current_host() -> str:
    """This machine's name, as used to scope declarations."""
    return socket.gethostname()


def _load_state_raw(vault_data: Path) -> dict:
    path = _state_file_path(vault_data)
    if not path.is_file():
        return {}
    raw = _load_yaml(path, "Modules state")
    version = raw.get("schema_version", 1)
    if version not in STATE_SCHEMA_VERSIONS:
        raise ConfigError(f"{path}: unsupported schema_version {version!r}; this engine knows {list(STATE_SCHEMA_VERSIONS)}")
    return raw


def load_state_file(vault_data: Path, host: str | None = None) -> dict[str, str]:
    """The declaration in force on this machine: module id -> absent|local|remote.

    The file lives in the vault, which is shared between machines, so a flat
    map declares the same thing everywhere. That was fine while every module
    was a network service; a module bound to one desktop needs to say so.
    Hence the ``hosts:`` section, whose entries override the shared map for
    that machine only. A file without it behaves exactly as before.
    """
    raw = _load_state_raw(vault_data)
    if not raw:
        return {}
    path = _state_file_path(vault_data)
    declared = raw.get("modules", {}) or {}
    if not isinstance(declared, dict):
        raise ConfigError(f"{path}: 'modules' must be a map")
    resolved = {str(k): str(v) for k, v in declared.items()}

    hosts = raw.get("hosts", {}) or {}
    if not isinstance(hosts, dict):
        raise ConfigError(f"{path}: 'hosts' must be a map of host name -> declarations")
    mine = hosts.get(host or current_host(), {}) or {}
    if not isinstance(mine, dict):
        raise ConfigError(f"{path}: declarations for host '{host or current_host()}' must be a map")
    for key, value in (mine.get("modules", {}) or {}).items():
        resolved[str(key)] = str(value)
    return resolved


def external_paths(vault_data: Path, host: str | None = None) -> list[str]:
    """Repositories this machine picks up as modules.

    Per host by nature: a module's checkout exists on the machine that has it,
    and listing it on a machine that does not would only produce a standing
    complaint about a directory that was never meant to be there.
    """
    raw = _load_state_raw(vault_data)
    if not raw:
        return []
    hosts = raw.get("hosts", {}) or {}
    mine = hosts.get(host or current_host(), {}) or {}
    if not isinstance(mine, dict):
        return []
    paths = mine.get("external", []) or []
    if not isinstance(paths, list):
        raise ConfigError(f"{_state_file_path(vault_data)}: 'external' must be a list of paths")
    return [str(p) for p in paths]


def team_pack_paths(vault_data: Path, host: str | None = None) -> list[str]:
    """Team folders declared by installed products on this machine.

    Per host by nature: an installed product exists where it exists. Each path is
    a team dir with team.yaml and roles/*.yaml in the same schema as the core team.
    Missing folders are tolerated by the loader (warning, not crash).
    """
    raw = _load_state_raw(vault_data)
    if not raw:
        return []
    hosts = raw.get("hosts", {}) or {}
    mine = hosts.get(host or current_host(), {}) or {}
    if not isinstance(mine, dict):
        return []
    paths = mine.get("team_packs", []) or []
    if not isinstance(paths, list):
        raise ConfigError(f"{_state_file_path(vault_data)}: 'team_packs' must be a list of paths")
    return [str(p) for p in paths]


def _env_gates_satisfied(module: ModuleDef, env: dict[str, str]) -> bool:
    if not module.env_gates:
        return True
    return all(env.get(gate) for gate in module.env_gates)


def derive_state(
    modules: dict[str, ModuleDef],
    state_file: dict[str, str],
    env: dict[str, str] | None = None,
) -> list[ModuleState]:
    """What each module actually is, right now, on this machine.

    Priority: the state file declares location; the env gates prove the
    module is active at all. A declared-but-not-gated module is reported as
    inactive with a note, never as silently running. A module with no state
    declaration falls back to the env gates (active => local is the honest
    default for a tunneled setup, where the endpoint is 127.0.0.1 either
    way).
    """
    resolved = env if env is not None else dict(os.environ)
    return _derive_state(modules, state_file, resolved)


def _derive_state(
    modules: dict[str, ModuleDef],
    state_file: dict[str, str],
    env: dict[str, str],
) -> list[ModuleState]:
    """Pure derivation from an already resolved environment."""
    results: list[ModuleState] = []
    for mid, module in modules.items():
        declared = state_file.get(mid)
        gated = _env_gates_satisfied(module, env)
        if declared is not None:
            if declared == "absent":
                results.append(ModuleState(module, "absent", "state-file"))
                continue
            if declared not in MODULE_STATES:
                results.append(ModuleState(
                    module, "absent", "state-file",
                    note=t("declared state '{declared}' is invalid; treated as absent", declared=declared),
                ))
                continue
            if not module.supports(declared):
                results.append(ModuleState(
                    module, "absent", "state-file",
                    note=t("module does not support state '{declared}'", declared=declared),
                ))
                continue
            if module.env_gates and not gated:
                results.append(ModuleState(
                    module, "absent", "env-gates",
                    note=t("declared {declared} but env gates {gates} are not set", declared=declared, gates=", ".join(module.env_gates)),
                    declared=declared,
                ))
                continue
            results.append(ModuleState(module, declared, "state-file"))
            continue
        # No declaration: a module with env gates speaks for itself; a
        # module without any gate stays absent until declared, because
        # nothing on the machine proves it is on.
        if not module.env_gates:
            results.append(ModuleState(module, "absent", "default"))
            continue
        if not gated:
            results.append(ModuleState(module, "absent", "env-gates"))
            continue
        results.append(ModuleState(
            module, "local", "env-gates",
            note=t("no state declared; active via env gates, location assumed local (a tunnel looks local either way)"),
        ))
    return results


def write_state_file(
    vault_data: Path,
    *,
    module: str | None = None,
    state: str | None = None,
    host: str | None = None,
    add_external: str | None = None,
    remove_external: str | None = None,
) -> Path:
    """Change one thing in the state file, preserving everything else.

    Rewriting the file from a flat map was safe while that was all it held;
    with per-host sections in it, a blind rewrite would silently drop the
    declarations of every other machine.
    """
    path = _state_file_path(vault_data)
    raw = _load_state_raw(vault_data)
    raw.setdefault("schema_version", 2)
    raw["schema_version"] = 2
    raw.setdefault("modules", {})
    hosts = raw.setdefault("hosts", {})

    if module is not None and state is not None:
        if host:
            section = hosts.setdefault(host, {})
            section.setdefault("modules", {})[module] = state
        else:
            raw["modules"][module] = state

    target_host = host or current_host()
    if add_external or remove_external:
        section = hosts.setdefault(target_host, {})
        listed = list(section.get("external", []) or [])
        if add_external and add_external not in listed:
            listed.append(add_external)
        if remove_external and remove_external in listed:
            listed.remove(remove_external)
        if listed:
            section["external"] = listed
        else:
            section.pop("external", None)

    # Drop host sections that ended up empty, so the file stays readable.
    for name in [h for h, body in hosts.items() if not body]:
        hosts.pop(name)
    if not hosts:
        raw.pop("hosts", None)

    return _write_state_file(path, raw)


def _write_state_file(path: Path, raw: dict) -> Path:
    """Serialize ``raw`` and publish it, but only when it actually changed."""
    header = (
        "# Module state, written by 'nexgen modules set' / 'modules add'.\n"
        "# Declares where each module runs: absent (off), local (this machine),\n"
        "# remote (a machine you own, reached over a tunnel).\n"
        "#\n"
        "# This file is shared between machines through the vault. Entries under\n"
        "# 'modules:' apply everywhere; entries under 'hosts.<name>:' apply only\n"
        "# to that machine, which is what a module bound to one desktop needs.\n"
        "# 'external:' lists repositories that declare themselves modules.\n"
    )
    body = yaml.safe_dump(raw, sort_keys=True, allow_unicode=True, default_flow_style=False)
    text = header + body
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        existing = path.read_text(encoding="utf-8")
    except (FileNotFoundError, OSError):
        existing = None
    if existing != text:
        atomic_write_text(path, text)
    return path


def prune_undeclared_modules(vault_data: Path, engine_root: Path) -> list[str]:
    """Drops the entries of modules this engine's catalog does not declare, and returns their names.

    A machine that declared `council`, `openclaw` or `firecrawl` before 4.0 keeps the declaration forever: nothing
    reads it and the doctor warns on every run, so one report line outlives the module by years. Only the shared
    map and this host's section are touched: another machine's `hosts.<name>` may name a module from a repository
    only that machine lists. The file is the Vault's, so the caller decides — `doctor --fix` does, a reading run
    never does.
    """
    catalog = load_catalog(engine_root, external=external_paths(vault_data))
    unknown = sorted(mid for mid in load_state_file(vault_data) if mid not in catalog)
    if not unknown:
        return []

    raw = _load_state_raw(vault_data)
    shared = raw.get("modules")
    if isinstance(shared, dict):
        for mid in unknown:
            shared.pop(mid, None)
    hosts = raw.get("hosts") or {}
    mine = hosts.get(current_host()) or {}
    if isinstance(mine.get("modules"), dict):
        for mid in unknown:
            mine["modules"].pop(mid, None)
        if not mine["modules"]:
            mine.pop("modules", None)
    # The same cleanup `write_state_file` does, so an emptied section does not stay behind as `{}`.
    for name in [name for name, body in hosts.items() if not body]:
        hosts.pop(name)
    if not hosts:
        raw.pop("hosts", None)
    _write_state_file(_state_file_path(vault_data), raw)
    return unknown


def modules_state(vault_data: Path | None = None, engine_root: Path | None = None) -> list[ModuleState]:
    """One-call inventory: catalog from the engine, state from the data root."""
    from nexgen_core.paths import resolve_engine_root
    root = resolve_vault_data(None, vault_data)
    root_engine = engine_root if engine_root is not None else resolve_engine_root()
    modules = load_catalog(root_engine, external=external_paths(root))
    state_file = load_state_file(root)
    return derive_state(modules, state_file)
