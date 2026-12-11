"""Deploy `vault-mcp` for each space of the registry, or the single instance when there is no registry.

One job: decide which instances a deploy covers and run the one deploy (`vault_mcp.deploy`) for each, with
its repository prepared first and its single write door installed after it answers.
Why it exists: the command a person types and the redeploy after an update must cover the same instances,
or an update would rebuild one space and leave the others on old code.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from nexgen_core.deploy import space_units, vault_mcp
from nexgen_core.files import atomic_write_bytes, write_private_text
from nexgen_core.i18n import t
from nexgen_core.spaces import COMMON, Space, SpacesError, env_names
from nexgen_core.stack import secrets

SEMANTIC_NETWORK = "nexgen-vault-spaces"


def _selected(vault_data: Path, only: str | None) -> list[Space]:
    """The spaces to deploy: all of the registry, or the one named."""
    try:
        registry = space_units.read_registry(vault_data)
    except SpacesError as exc:
        raise vault_mcp.DeployError(str(exc)) from exc
    spaces = registry.spaces if registry else {}
    if only is None:
        return list(spaces.values())
    if only not in spaces:
        raise vault_mcp.DeployError(t(
            "no space '{space}' in {file}", space=only, file=Path(vault_data) / space_units.REGISTRY_RELATIVE,
        ))
    return [spaces[only]]


def _instances(engine_root: Path, vault_data: Path, only: str | None) -> list[space_units.Instance]:
    main_env = secrets.read_env_file(vault_mcp.env_path(engine_root))
    return [space_units.instance_of(engine_root, vault_data, space, main_env) for space in _selected(vault_data, only)]


def plan(engine_root: Path, vault_data: Path, only: str | None = None) -> list[dict]:
    """What a deploy would create, per space. Reads only."""
    return [{
        "space": item.space.name, "container": item.container, "port": item.space.port,
        "repository": item.bare, "worktree": item.worktree, "compose": str(item.compose),
        "semantic_index": bool(item.semantic_rag_source),
        "url_variable": env_names(item.space.name)[0], "token_variable": env_names(item.space.name)[1],
    } for item in _instances(engine_root, vault_data, only)]


def _provision(engine_root: Path, item: space_units.Instance, runner: Callable, *, single_door: bool) -> None:
    """The space's repository and hooks. The door closes only once the instance that writes it answers.

    The `common` space still takes pushes that change `03-INFRA/` alone: the manifest and the registry
    travel by `nexgen vault push`.
    """
    env = {"VAULT_BARE_DIR": item.bare, "VAULT_WORKTREE_DIR": item.worktree}
    if single_door:
        env["VAULT_SINGLE_DOOR"] = "1"
        env["VAULT_DOOR_ALLOWS"] = "03-INFRA/" if item.space.name == COMMON else ""
    script = vault_mcp.engine_tree(engine_root) / "provision-vault-repo.sh"
    done = runner(["bash", str(script)], env=env)
    if done.returncode != 0:
        raise vault_mcp.DeployError(t(
            "the repository of space '{space}' could not be prepared (exit {code})",
            space=item.space.name, code=done.returncode,
        ))


def _semantic_index(item: space_units.Instance, runner: Callable) -> None:
    """Build and start one RAG index from this space's archive when the add-on is configured."""
    if not item.semantic_rag_source:
        return
    source_dir = Path(item.semantic_rag_source).expanduser().resolve()
    compose = source_dir / "docker-compose.yml"
    if not compose.is_file():
        raise vault_mcp.DeployError(t(
            "the semantic RAG add-on is missing its docker-compose.yml: {path}", path=compose,
        ))
    network = runner(["docker", "network", "inspect", SEMANTIC_NETWORK])
    if network.returncode != 0:
        created = runner(["docker", "network", "create", SEMANTIC_NETWORK])
        if created.returncode != 0:
            raise vault_mcp.DeployError(t(
                "the semantic search network could not be created (exit {code})", code=created.returncode,
            ))
    item.directory.mkdir(parents=True, exist_ok=True)
    env_file = item.directory / "semantic.env"
    try:
        # Private: the file carries this space's search secret, which the add-on asks for on every search.
        write_private_text(env_file, "\n".join((
            f"SPACE_NAME={item.space.name}",
            f"CORPUS_PATH={item.worktree}",
            "PUBLISH_PORT=127.0.0.1:",
            f"VAULT_SPACES_NETWORK={SEMANTIC_NETWORK}",
            f"{space_units.SEMANTIC_TOKEN_VARIABLE}={space_units.semantic_token(item)}",
            "",
        )))
    except OSError as exc:
        raise vault_mcp.DeployError(t(
            "the search settings of space '{space}' could not be written: {path}",
            space=item.space.name, path=env_file,
        )) from exc
    result = runner([
        "docker", "compose", "--env-file", str(env_file), "-f", str(compose),
        "-p", f"semantic-{item.space.name}", "up", "-d", "--build",
    ])
    if result.returncode != 0:
        raise vault_mcp.DeployError(t(
            "the semantic index for space '{space}' could not be prepared (exit {code})",
            space=item.space.name, code=result.returncode,
        ))


def _unit(engine_root: Path, item: space_units.Instance, base: Path, token: str, previous: Path | None) -> vault_mcp.Unit:
    """How to start, check and undo this instance."""
    main_env = vault_mcp.env_path(engine_root)
    env_files = (main_env, item.env_file)
    rollback = (previous, env_files) if previous else (item.compose, env_files)
    if previous is None and item.space.name == COMMON:
        # The first time, what ran before is the single instance of the shipped compose file.
        rollback = (base / vault_mcp.COMPOSE_FILE, (main_env,))
    return vault_mcp.Unit(
        container=item.container, compose=item.compose, env_files=env_files, token=token,
        url=f"http://127.0.0.1:{item.space.port}/mcp", rollback=rollback,
    )


def _deploy_one(engine_root: Path, item: space_units.Instance, source: Path, **options) -> vault_mcp.DeployResult:
    """Write one instance, deploy it, and leave its previous compose file in place when it fails."""
    runner = options.get("runner", vault_mcp.run_command)
    previous = None
    if item.compose.is_file():
        previous = item.compose.with_name("docker-compose.previous.yml")
        atomic_write_bytes(previous, item.compose.read_bytes())
    _provision(engine_root, item, runner, single_door=False)
    _semantic_index(item, runner)
    token = space_units.write_instance(source, item)
    try:
        result = vault_mcp.deploy(
            engine_root, source=source, unit=_unit(engine_root, item, source, token, previous), **options,
        )
    except vault_mcp.DeployError:
        if previous:
            previous.replace(item.compose)
        else:
            item.compose.unlink(missing_ok=True)
        raise
    _provision(engine_root, item, runner, single_door=True)
    return result


def deploy_spaces(
    engine_root: Path, vault_data: Path, *, only: str | None = None, source: Path | None = None,
    out: Callable[[str], None] = print, done: list | None = None, **options,
) -> list[tuple[str, vault_mcp.DeployResult]]:
    """Deploy the selected spaces in registry order, stopping at the first that fails."""
    main_env = secrets.read_env_file(vault_mcp.env_path(engine_root))
    if not main_env.get("VAULT_MCP_UID"):
        raise vault_mcp.NotDeployedHere(t(
            "no VAULT_MCP_UID in {file}: run bootstrap-vps.sh first", file=vault_mcp.env_path(engine_root),
        ))
    source_path = vault_mcp.source_dir(engine_root, source, environ=options.get("environ"))
    results = [] if done is None else done
    for item in _instances(engine_root, vault_data, only):
        out(t("Space '{space}' on port {port}", space=item.space.name, port=item.space.port))
        results.append((item.space.name, _deploy_one(engine_root, item, source_path, out=out, **options)))
    return results


def has_registry(vault_data: Path) -> bool:
    return (Path(vault_data) / space_units.REGISTRY_RELATIVE).is_file()


def deploy_installed(engine_root: Path, vault_data: Path, **options) -> None:
    """What this server runs: one instance per space, or the single instance."""
    if has_registry(vault_data):
        deploy_spaces(engine_root, vault_data, **options)
    else:
        vault_mcp.deploy(engine_root, **options)
