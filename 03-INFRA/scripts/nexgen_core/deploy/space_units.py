"""One deploy unit per memory space: the compose file, the environment and the folders of each instance.

One job: turn the spaces registry (`mcp/spaces.yaml`, beside the MCP manifest in the Vault) into the files
one `vault-mcp` instance per space is started from. No Docker is called here and nothing is built.
Why it exists: a company keeps rooms apart with separate instances (own container, repository, port and
tokens), and a person must not copy a compose file by hand for each. The shipped compose file stays the one
description of the service: an instance is that file with the few values that differ.

A Vault with no registry has no spaces: nothing here runs and the single instance is deployed as before.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml

from nexgen_core.errors import NexgenError
from nexgen_core.files import atomic_write_text, write_private_text
from nexgen_core.i18n import t
from nexgen_core.stack import secrets

REGISTRY_RELATIVE = Path("03-INFRA") / "agent-universal-layer" / "mcp" / "spaces.yaml"
#: The company-wide space. It keeps today's variable names, container and repository.
COMMON = "common"
PROBE_VARIABLE = "VAULT_PROBE_TOKEN"
#: Where the repositories of the spaces live on the server, unless `VAULT_SPACES_ROOT` says otherwise.
DEFAULT_REPOS_ROOT = "/opt"
_SPACE_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
_REPO_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class RegistryError(NexgenError, RuntimeError):
    """The spaces registry cannot be trusted, so nothing is deployed from it."""


@dataclass(frozen=True)
class Space:
    name: str
    repo: str
    port: int
    nodes: tuple[str, ...] | None  # None: every computer
    read_only_nodes: tuple[str, ...]

    def variable(self, kind: str) -> str:
        """The name of this space's `URL` or `TOKEN` variable on the computers."""
        stem = "LIBRARY" if self.name == COMMON else self.name.upper().replace("-", "_")
        return f"VAULT_{stem}_{kind}"


@dataclass(frozen=True)
class Instance:
    """Where one space's instance lives on this server."""

    space: Space
    directory: Path
    worktree: str
    bare: str
    clients_file: Path
    legacy_token: bool

    @property
    def container(self) -> str:
        return "vault-mcp" if self.space.name == COMMON else f"vault-mcp-{self.space.name}"

    @property
    def compose(self) -> Path:
        return self.directory / "docker-compose.yml"

    @property
    def env_file(self) -> Path:
        return self.directory / "instance.env"


def _space_from(name: object, entry: object) -> Space:
    """One registry entry, checked: its names become folders and container names."""
    if not isinstance(name, str) or not _SPACE_NAME.match(name) or not isinstance(entry, dict):
        raise RegistryError(t("spaces.yaml: {name} is not a valid space", name=repr(name)))
    repo, port = entry.get("repo"), entry.get("port")
    nodes, read_only = entry.get("nodes"), entry.get("read_only_nodes", [])
    if not isinstance(repo, str) or not _REPO_NAME.match(repo) or type(port) is not int or not 0 < port < 65536:
        raise RegistryError(t("spaces.yaml: space {name} needs a 'repo' name and a 'port' number", name=name))
    lists = [read_only] if nodes == "all" else [read_only, nodes]
    if not all(isinstance(item, list) and all(isinstance(node, str) for node in item) for item in lists):
        raise RegistryError(t("spaces.yaml: space {name} needs 'nodes: all' or a list of computers", name=name))
    return Space(name, repo, port, None if nodes == "all" else tuple(nodes), tuple(read_only))


def _read_registry(vault_data: Path) -> dict[str, Space]:
    """The Vault's spaces, or {} when it has no registry. To be replaced by the computer side's reader."""
    path = Path(vault_data) / REGISTRY_RELATIVE
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        entries = data["spaces"].items()
    except (OSError, UnicodeDecodeError, yaml.YAMLError, KeyError, TypeError, AttributeError) as exc:
        raise RegistryError(t("{path} cannot be read as a spaces registry", path=path)) from exc
    spaces = {space.name: space for space in (_space_from(name, entry) for name, entry in entries)}
    for field in ("port", "repo"):
        if len({getattr(space, field) for space in spaces.values()}) != len(spaces):
            raise RegistryError(t("spaces.yaml: two spaces share one '{field}'", field=field))
    return spaces


def addresses(vault_data: Path, environ: Mapping[str, str], *, on_server: bool) -> dict[str, str]:
    """The MCP address of each space as this machine reaches it; {} without a registry.

    The server asks its own ports. A computer asks only the spaces it has an address for.
    """
    found: dict[str, str] = {}
    for name, space in _read_registry(vault_data).items():
        url = f"http://127.0.0.1:{space.port}/mcp" if on_server else environ.get(space.variable("URL"), "")
        if url:
            found[name] = url
    return found


def instances_root(engine_root: Path) -> Path:
    return Path(engine_root) / "deploy" / "spaces"


def instance_of(engine_root: Path, space: Space, main_env: Mapping[str, str]) -> Instance:
    """The folders of one space. The common space keeps the repository and keys this server already has."""
    directory = instances_root(engine_root) / space.name
    root = main_env.get("VAULT_SPACES_ROOT") or DEFAULT_REPOS_ROOT
    worktree, bare = f"{root}/{space.repo}", f"{root}/{space.repo}.git"
    clients, legacy = directory / "access" / "clients.json", False
    if space.name == COMMON:
        worktree = main_env.get("VAULT_WORKTREE_DIR") or worktree
        bare = main_env.get("VAULT_BARE_DIR") or bare
        existing = main_env.get("VAULT_MCP_CLIENTS_FILE")
        clients = Path(existing) if existing else clients
        # Computers that still hold the single token keep working until the owner turns it off. A server
        # that already issued keys had turned it off unless it said otherwise, and stays that way.
        legacy = (main_env.get("VAULT_MCP_ALLOW_LEGACY_TOKEN") or str(not existing)).strip().lower() == "true"
    return Instance(space, directory, worktree, bare, clients, legacy)


def render_compose(base: Path, instance: Instance) -> str:
    """The shipped compose file with this instance's name, port, folders and access."""
    document = yaml.safe_load((base / "docker-compose.yml").read_text(encoding="utf-8"))
    service = document["services"]["vault-mcp"]
    document["name"] = service["container_name"] = instance.container
    service["build"]["context"] = base.as_posix()
    if instance.space.name != COMMON:
        tag = service["image"].rstrip("}").rsplit(":", 1)[-1]
        service["image"] = f"{instance.container}:{tag}"
    service["ports"] = [f"127.0.0.1:{instance.space.port}:8080"]
    environment = service["environment"]
    environment["VAULT_TOKEN"] = "${VAULT_LIBRARY_TOKEN:-}" if instance.legacy_token else ""
    environment["VAULT_MCP_CLIENTS_FILE"] = f"/run/vault-mcp/{instance.clients_file.name}"
    environment["VAULT_MCP_ALLOW_LEGACY_TOKEN"] = "true" if instance.legacy_token else "false"
    environment[PROBE_VARIABLE] = f"${{{PROBE_VARIABLE}:?run nexgen deploy vault-mcp}}"
    # The folder, not the file: a token command replaces the file, and a file mount would keep the old one.
    service["volumes"] = [
        f"{instance.worktree}:/vault:rw",
        f"{instance.bare}:/vault.git:rw",
        f"{instance.clients_file.parent.as_posix()}:/run/vault-mcp:ro",
    ]
    return "# Written by 'nexgen deploy vault-mcp' from spaces.yaml: edit that, not this.\n" + yaml.safe_dump(
        document, sort_keys=False, width=1000,
    )


def probe_token(instance: Instance) -> str:
    """The instance's own read-only token for the deploy's check; made once, never printed."""
    return secrets.read_env_file(instance.env_file).get(PROBE_VARIABLE) or secrets.generate()


def write_instance(base: Path, instance: Instance) -> str:
    """Write the instance's files and return its probe token. Existing tokens are never touched."""
    token = probe_token(instance)
    instance.clients_file.parent.mkdir(parents=True, exist_ok=True)
    if not instance.clients_file.exists():
        write_private_text(instance.clients_file, '{"clients": []}\n')
    instance.directory.mkdir(parents=True, exist_ok=True)
    write_private_text(instance.env_file, "".join(f"{key}={value}\n" for key, value in (
        (PROBE_VARIABLE, token), ("VAULT_MCP_PORT", instance.space.port),
        ("VAULT_WORKTREE_DIR", instance.worktree), ("VAULT_BARE_DIR", instance.bare),
    )))
    space = instance.space
    atomic_write_text(instance.directory / "space.json", json.dumps({
        "clients_file": str(instance.clients_file),
        "token_variable": space.variable("TOKEN"),
        "nodes": "all" if space.nodes is None else list(space.nodes),
        "read_only_nodes": list(space.read_only_nodes),
    }, indent=2) + "\n")
    atomic_write_text(instance.compose, render_compose(base, instance))
    return token
