"""What the registry means on this computer: its connectors, its skills, its keys.

One job: apply the registry to the MCP servers and the skills this machine is about to be given. The renderer, the
gateway, the secrets deposit and the checks all ask here. With no `spaces.yaml` beside the manifest every function
answers "unchanged".
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from nexgen_core.config import RUNTIMES
from nexgen_core.mcp_placement import GATEWAY
from nexgen_core.paths import mcp_manifest
from nexgen_core.spaces import reader
from nexgen_core.spaces.model import COMMON, Registry, Space, env_names

#: The company connector as the manifest template declares it, for a manifest that does not carry one.
_CONNECTOR = {"transport": "http", "tier": "core", "timeouts": {"startup": 120, "tool": 120}, "targets": list(RUNTIMES)}
_COMMON_CONNECTOR = "vault-library"


def computer_name() -> str:
    """This computer's name, the same the engine uses to scope the other declarations of a shared Vault."""
    from nexgen_core.modules import current_host

    return current_host()


def registry_path(manifest_path: Path) -> Path:
    """The registry lives beside the MCP manifest."""
    return Path(manifest_path).with_name(reader.FILE_NAME)


def registry_of_vault(vault_data: Path) -> Registry | None:
    return reader.load(registry_path(mcp_manifest(Path(vault_data))))


def connector_entry(space: Space, servers: dict[str, Any], common_connector: str = _COMMON_CONNECTOR) -> dict[str, Any]:
    """A space's connector: the shape of the company one, with this space's own variable names."""
    url, token = env_names(space.name)
    template = servers.get(common_connector) or servers.get(_COMMON_CONNECTOR)
    entry = dict(template) if isinstance(template, dict) else dict(_CONNECTOR)
    entry.pop("windows", None)
    auth = entry.get("auth")
    entry.update(url="${%s}" % url, url_env=url, require_env=url,
                 auth={**(auth if isinstance(auth, dict) else {"type": "bearer"}), "env": token})
    return entry


def _withheld(registry: Registry, servers: dict[str, Any], computer: str) -> set[str]:
    granted = registry.access(computer)
    connectors = {space.connector for space in registry.spaces.values()}
    names = {space.connector for name, space in registry.spaces.items() if name not in granted}
    roles = registry.roles_of(computer)
    if roles and all(role.mcp is not None for role in roles):
        allowed_mcp = {name for role in roles for name in role.mcp or ()}
        names |= {name for name in servers if name not in allowed_mcp and name not in connectors and name != GATEWAY}
    return names


def withheld(servers: dict[str, Any], manifest_path: Path, computer: str | None = None) -> set[str]:
    """The connector names this computer does not get: spaces not given to it, servers its role leaves out."""
    registry = reader.load(registry_path(manifest_path))
    if registry is None:
        return set()
    return _withheld(registry, servers, computer or computer_name())


def allowed(servers: dict[str, Any], manifest_path: Path) -> dict[str, Any]:
    """The declared servers without the withheld ones."""
    hidden = withheld(servers, manifest_path)
    return {name: srv for name, srv in servers.items() if name not in hidden} if hidden else servers


def effective(servers: dict[str, Any], manifest_path: Path, computer: str | None = None) -> dict[str, Any]:
    """The servers this computer is given: the allowed ones, plus one connector per space it was granted."""
    registry = reader.load(registry_path(manifest_path))
    if registry is None:
        return servers
    computer = computer or computer_name()
    hidden = _withheld(registry, servers, computer)
    result = {name: srv for name, srv in servers.items() if name not in hidden}
    common = registry.spaces.get(COMMON)
    for name in registry.access(computer):
        space = registry.spaces[name]
        if space.connector not in servers:
            result[space.connector] = connector_entry(space, servers, common.connector if common else _COMMON_CONNECTOR)
    return result


def skills_allowed(vault_data: Path) -> set[str] | None:
    """The skills this computer's role allows, or None when nothing narrows them."""
    registry = registry_of_vault(vault_data)
    roles = registry.roles_of(computer_name()) if registry else ()
    if not roles or any(role.skills is None for role in roles):
        return None
    return {skill for role in roles for skill in role.skills or ()}


def key_names_here() -> set[str]:
    """The key names this computer holds (deposit or environment); never a value."""
    from nexgen_core import deposit_env

    return deposit_env.names_here()


def status(registry: Registry, computer: str | None = None, held: set[str] | None = None) -> list[dict]:
    """Per space given to this computer: access, variable names and whether each is here."""
    computer = computer or computer_name()
    held = key_names_here() if held is None else held
    rows = []
    for name, access in registry.access(computer).items():
        space = registry.spaces[name]
        url, token = env_names(name)
        rows.append({"space": name, "title": space.title, "connector": space.connector, "access": access,
                     "token": token, "token_present": token in held, "address": url, "address_present": url in held})
    return rows


def extra_tokens(registry: Registry, computer: str | None = None, held: set[str] | None = None) -> list[tuple[str, str]]:
    """(space, token name) for every key held here of a space the registry does not give this computer."""
    computer = computer or computer_name()
    held = key_names_here() if held is None else held
    granted = registry.access(computer)
    return [(name, env_names(name)[1]) for name in registry.spaces if name not in granted and env_names(name)[1] in held]
