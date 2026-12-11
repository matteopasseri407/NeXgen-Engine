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
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml

from nexgen_core.files import atomic_write_text, write_private_text
from nexgen_core.spaces import COMMON, Registry, Space, env_names, load
from nexgen_core.stack import secrets

REGISTRY_RELATIVE = Path("03-INFRA") / "agent-universal-layer" / "mcp" / "spaces.yaml"
PROBE_VARIABLE = "VAULT_PROBE_TOKEN"
#: The variable that carries a space's search secret: the compose file names it, the private env file holds it.
SEMANTIC_TOKEN_VARIABLE = "SEMANTIC_TOKEN"
#: Where the repositories of the spaces live on the server, unless `VAULT_SPACES_ROOT` says otherwise.
DEFAULT_REPOS_ROOT = "/opt"


@dataclass(frozen=True)
class Instance:
    """Where one space's instance lives on this server."""

    space: Space
    directory: Path
    worktree: str
    bare: str
    clients_file: Path
    legacy_token: bool
    registry: Path
    semantic_rag_source: str | None = None

    @property
    def container(self) -> str:
        return "vault-mcp" if self.space.name == COMMON else f"vault-mcp-{self.space.name}"

    @property
    def compose(self) -> Path:
        return self.directory / "docker-compose.yml"

    @property
    def env_file(self) -> Path:
        return self.directory / "instance.env"


def read_registry(vault_data: Path) -> Registry | None:
    """The Vault's registry through its one reader; None when there is no file. Raises `SpacesError`."""
    return load(Path(vault_data) / REGISTRY_RELATIVE)


def addresses(vault_data: Path, environ: Mapping[str, str], *, on_server: bool) -> dict[str, str]:
    """The MCP address of each space as this machine reaches it; {} without a registry.

    The server asks its own ports. A computer asks only the spaces it has an address for.
    """
    found: dict[str, str] = {}
    registry = read_registry(vault_data)
    for name, space in (registry.spaces if registry else {}).items():
        url = f"http://127.0.0.1:{space.port}/mcp" if on_server else environ.get(env_names(name)[0], "")
        if url:
            found[name] = url
    return found


def instances_root(engine_root: Path) -> Path:
    return Path(engine_root) / "deploy" / "spaces"


def instance_of(engine_root: Path, vault_data: Path, space: Space, main_env: Mapping[str, str]) -> Instance:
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
    semantic_source = (main_env.get("NEXGEN_SEMANTIC_RAG_SOURCE") or "").strip() or None
    return Instance(space, directory, worktree, bare, clients, legacy,
                    Path(vault_data).resolve() / REGISTRY_RELATIVE, semantic_source)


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
    environment["VAULT_SPACE_NAME"] = instance.space.name
    if instance.semantic_rag_source:
        environment["SEMANTIC_ENABLED"] = "true"
        environment["SEMANTIC_URL"] = f"http://semantic-search-{instance.space.name}:8080"
        environment[SEMANTIC_TOKEN_VARIABLE] = f"${{{SEMANTIC_TOKEN_VARIABLE}:?run nexgen deploy vault-mcp}}"
        service["networks"] = {"default": {}, "vault-spaces": {}}
        document["networks"] = {"vault-spaces": {"external": True, "name": "nexgen-vault-spaces"}}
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


def semantic_token(instance: Instance) -> str:
    """This space's search secret: made once into the instance's private env file, never printed.

    The compose file only names the variable, so no secret is ever written where it would be read by
    anything but the two containers that must know it.
    """
    existing = secrets.read_env_file(instance.env_file)
    if existing.get(SEMANTIC_TOKEN_VARIABLE):
        return existing[SEMANTIC_TOKEN_VARIABLE]
    made = secrets.generate()
    instance.directory.mkdir(parents=True, exist_ok=True)
    values = dict(existing, **{SEMANTIC_TOKEN_VARIABLE: made})
    write_private_text(instance.env_file, "".join(f"{key}={value}\n" for key, value in values.items()))
    return made


def write_instance(base: Path, instance: Instance) -> str:
    """Write the instance's files and return its probe token. Existing tokens are never touched."""
    token = probe_token(instance)
    instance.clients_file.parent.mkdir(parents=True, exist_ok=True)
    if not instance.clients_file.exists():
        write_private_text(instance.clients_file, '{"clients": []}\n')
    instance.directory.mkdir(parents=True, exist_ok=True)
    pairs = [
        (PROBE_VARIABLE, token), ("VAULT_MCP_PORT", instance.space.port),
        ("VAULT_WORKTREE_DIR", instance.worktree), ("VAULT_BARE_DIR", instance.bare),
    ]
    semantic = secrets.read_env_file(instance.env_file).get(SEMANTIC_TOKEN_VARIABLE)
    if semantic:  # made by the semantic index step, and kept across every redeploy
        pairs.append((SEMANTIC_TOKEN_VARIABLE, semantic))
    write_private_text(instance.env_file, "".join(f"{key}={value}\n" for key, value in pairs))
    atomic_write_text(instance.directory / "space.json", json.dumps({
        "clients_file": str(instance.clients_file),
        "token_variable": env_names(instance.space.name)[1],
        "registry": str(instance.registry),
    }, indent=2) + "\n")
    atomic_write_text(instance.compose, render_compose(base, instance))
    return token
