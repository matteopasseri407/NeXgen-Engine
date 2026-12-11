"""One vault-mcp instance per memory space: what a deploy writes, runs, checks and undoes.

No Docker, no server and no shell run here: the runner and the probe are stand-ins that remember what they
were asked, as in the single-instance deploy tests. Tokens are made up or generated inside tmp_path.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ENGINE = Path(__file__).resolve().parents[2]
for extra in (ENGINE / "scripts", ENGINE / "deploy" / "vault-mcp" / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from nexgen_core.deploy import probe, space_deploy, space_units, vault_mcp  # noqa: E402 - sys.path shim
from vault_mcp_server.computers import load_space  # noqa: E402

EXAMPLE = ENGINE / "agent-universal-layer" / "mcp" / "spaces.yaml.example"


class Programs:
    """git, bash and docker that only take notes."""

    def __init__(self):
        self.calls: list[list[str]] = []
        self.envs: list[dict] = []

    def __call__(self, args, *, env=None):
        self.calls.append(list(args))
        self.envs.append(dict(env or {}))
        out = "0123456789abcdef\n" if args[0] == "git" else ""
        return subprocess.CompletedProcess(args, 1 if "inspect" in args else 0, out, "")


@pytest.fixture(autouse=True)
def _english():
    from nexgen_core import i18n

    i18n.set_language("en")
    yield
    i18n.set_language(None)


def _install(tmp_path: Path, *, registry: str | None = None, env: str = "") -> tuple[Path, Path]:
    """A server: the engine's stack folder with the real compose file, its .env, and the company Vault."""
    engine, vault = tmp_path / "engine", tmp_path / "vault"
    stack = engine / "deploy" / "vault-mcp"
    (stack / "src").mkdir(parents=True)
    shutil.copy2(ENGINE / "deploy" / "vault-mcp" / "docker-compose.yml", stack)
    for name in ("pyproject.toml", "Dockerfile", "README.md", "LICENSE"):
        (stack / name).write_text("x\n", encoding="utf-8")
    (engine / "deploy" / ".env").write_text(
        f"VAULT_MCP_UID=1000\nVAULT_MCP_GID=1000\nVAULT_LIBRARY_TOKEN=made-up\n{env}", encoding="utf-8")
    target = vault / space_units.REGISTRY_RELATIVE
    target.parent.mkdir(parents=True)
    target.write_text(registry or EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    return engine, vault


def _deploy(engine: Path, vault: Path, tmp_path: Path, programs: Programs, *, answers: bool = True, **extra):
    def probe_fn(url, *, token, timeout):
        if not answers:
            raise probe.ProbeError("nothing there")
        return ["read_note"]

    return space_deploy.deploy_spaces(
        engine, vault, runner=programs, probe_fn=probe_fn, state_dir=tmp_path / "state", attempts=1, delay=0,
        environ={}, out=lambda _line: None, **extra,
    )


def _compose(engine: Path, space: str) -> dict:
    return yaml.safe_load((engine / "deploy" / "spaces" / space / "docker-compose.yml").read_text(encoding="utf-8"))


def test_each_space_gets_its_own_container_port_repository_and_access(tmp_path):
    engine, vault = _install(tmp_path)
    programs = Programs()

    done = _deploy(engine, vault, tmp_path, programs)

    assert [name for name, _ in done] == ["common", "administration", "client-nda"]
    common, admin_space = _compose(engine, "common"), _compose(engine, "administration")
    service = admin_space["services"]["vault-mcp"]
    assert (admin_space["name"], service["container_name"]) == ("vault-mcp-administration",) * 2
    assert service["ports"] == ["127.0.0.1:8788:8080"]
    assert service["volumes"][:2] == ["/opt/vault-administration:/vault:rw", "/opt/vault-administration.git:/vault.git:rw"]
    assert service["volumes"][2].endswith("spaces/administration/access:/run/vault-mcp:ro")
    assert service["environment"]["VAULT_TOKEN"] == ""  # the company token never opens a restricted space
    assert service["environment"]["VAULT_MCP_ALLOW_LEGACY_TOKEN"] == "false"
    kept = common["services"]["vault-mcp"]
    assert (common["name"], kept["container_name"], kept["image"].split(":")[0]) == ("vault-mcp", "vault-mcp", "${VAULT_MCP_IMAGE")
    assert kept["volumes"][0] == "/opt/knowledge-vault:/vault:rw"
    assert kept["environment"]["VAULT_TOKEN"] == "${VAULT_LIBRARY_TOKEN:-}"
    builds = [call for call in programs.calls if "build" in call]
    assert [call.count("--env-file") for call in builds] == [2, 2, 2]


def test_company_spaces_get_distinct_semantic_indexes_and_routes(tmp_path):
    addon = tmp_path / "hybrid-rag"
    addon.mkdir()
    (addon / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
    registry = """\
spaces:
  common:
    title: Common
    connector: vault-library
    repo: knowledge-vault
    port: 8787
    nodes: all
  administration:
    title: Administration
    connector: vault-administration
    repo: vault-administration
    port: 8788
    nodes: [office-1]
  client-nda:
    title: Client NDA
    connector: vault-client-nda
    repo: vault-client-nda
    port: 8789
    nodes: [office-2]
"""
    engine, vault = _install(tmp_path, registry=registry,
                             env=f"NEXGEN_SEMANTIC_RAG_SOURCE={addon}\n")
    programs = Programs()

    _deploy(engine, vault, tmp_path, programs)

    from nexgen_core.spaces.reader import load

    grants = load(vault / space_units.REGISTRY_RELATIVE)
    assert grants.access("office-1") == {"common": "write", "administration": "write"}
    assert grants.access("office-2") == {"common": "write", "client-nda": "write"}
    for space in ("common", "administration", "client-nda"):
        service = _compose(engine, space)["services"]["vault-mcp"]
        assert service["environment"]["SEMANTIC_ENABLED"] == "true"
        assert service["environment"]["SEMANTIC_URL"] == f"http://semantic-search-{space}:8080"
        assert service["environment"]["SEMANTIC_TOKEN"] == "${SEMANTIC_TOKEN:?run nexgen deploy vault-mcp}"
        assert "vault-spaces" in service["networks"]
        semantic_env = (engine / "deploy" / "spaces" / space / "semantic.env").read_text(encoding="utf-8")
        assert f"SPACE_NAME={space}" in semantic_env
        assert "PUBLISH_PORT=127.0.0.1:" in semantic_env
        secrets = [line.split("=", 1)[1] for line in semantic_env.splitlines() if line.startswith("SEMANTIC_TOKEN=")]
        assert len(secrets) == 1 and len(secrets[0]) >= 16
        # The secret belongs to the private env file only: the compose file that is read and copied has a name.
        assert secrets[0] not in (engine / "deploy" / "spaces" / space / "docker-compose.yml").read_text(encoding="utf-8")
    assert "CORPUS_PATH=/opt/vault-administration" in (engine / "deploy" / "spaces" / "administration" / "semantic.env").read_text(encoding="utf-8")


def test_each_space_keeps_its_own_search_secret_across_redeploys(tmp_path):
    addon = tmp_path / "hybrid-rag"
    addon.mkdir()
    (addon / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
    engine, vault = _install(tmp_path, env=f"NEXGEN_SEMANTIC_RAG_SOURCE={addon}\n")
    path = engine / "deploy" / "spaces" / "administration" / "semantic.env"

    _deploy(engine, vault, tmp_path, Programs(), only="administration")
    first = path.read_text(encoding="utf-8")
    _deploy(engine, vault, tmp_path, Programs(), only="administration")

    assert path.read_text(encoding="utf-8") == first
    assert "SEMANTIC_TOKEN=" in first


def test_the_repository_is_prepared_first_and_its_single_door_closed_after(tmp_path):
    engine, vault = _install(tmp_path)
    programs = Programs()

    _deploy(engine, vault, tmp_path, programs, only="administration")

    steps = [("provision", env.get("VAULT_SINGLE_DOOR")) if call[0] == "bash" else ("up", None)
             for call, env in zip(programs.calls, programs.envs) if call[0] == "bash" or "up" in call]
    assert steps == [("provision", None), ("up", None), ("provision", "1")]
    assert programs.envs[[c[0] for c in programs.calls].index("bash")]["VAULT_BARE_DIR"] == "/opt/vault-administration.git"
    assert not (engine / "deploy" / "spaces" / "common").exists()


def test_only_the_common_door_lets_the_infrastructure_folder_through(tmp_path):
    engine, vault = _install(tmp_path)
    programs = Programs()

    _deploy(engine, vault, tmp_path, programs)

    allows = {env["VAULT_BARE_DIR"]: env["VAULT_DOOR_ALLOWS"] for env in programs.envs if env.get("VAULT_SINGLE_DOOR")}
    assert allows["/opt/knowledge-vault.git"] == "03-INFRA/"
    assert allows["/opt/vault-administration.git"] == ""


def test_what_the_deploy_writes_is_what_the_token_command_reads_and_a_redeploy_keeps_it(tmp_path):
    engine, vault = _install(tmp_path)
    _deploy(engine, vault, tmp_path, Programs())
    folder = engine / "deploy" / "spaces" / "administration"
    access = load_space("administration", engine / "deploy" / "spaces")
    first = (folder / "instance.env").read_text(encoding="utf-8")
    access.clients_file.write_text('{"clients": [], "kept": true}\n', encoding="utf-8")

    _deploy(engine, vault, tmp_path, Programs())

    assert (access.token_variable, access.registry) == (
        "VAULT_ADMINISTRATION_TOKEN", (vault / space_units.REGISTRY_RELATIVE).resolve())
    assert [access.mode_for(name, False) for name in ("office-1", "office-2", "design-1")] == [
        "read-write", "read", "read"]
    assert load_space("common", engine / "deploy" / "spaces").token_variable == "VAULT_LIBRARY_TOKEN"
    assert (folder / "instance.env").read_text(encoding="utf-8") == first and "VAULT_PROBE_TOKEN=" in first
    assert "kept" in access.clients_file.read_text(encoding="utf-8")


def test_a_server_that_already_issued_keys_keeps_them_and_keeps_the_single_token_off(tmp_path):
    keys = tmp_path / "state-dir" / "clients.json"
    engine, vault = _install(tmp_path, env=f"VAULT_MCP_CLIENTS_FILE={keys}\n")
    keys.parent.mkdir()
    keys.write_text('{"clients": []}\n', encoding="utf-8")

    _deploy(engine, vault, tmp_path, Programs(), only="common")

    service = _compose(engine, "common")["services"]["vault-mcp"]
    assert service["volumes"][2] == f"{keys.parent.as_posix()}:/run/vault-mcp:ro"
    assert service["environment"]["VAULT_TOKEN"] == ""


def test_an_instance_that_does_not_answer_leaves_no_new_files_to_be_mistaken_for_it(tmp_path):
    engine, vault = _install(tmp_path)
    programs = Programs()

    with pytest.raises(vault_mcp.DeployError, match="did not answer"):
        _deploy(engine, vault, tmp_path, programs, answers=False)

    assert not (engine / "deploy" / "spaces" / "common" / "docker-compose.yml").exists()
    assert not (engine / "deploy" / "spaces" / "administration").exists()
    assert [env.get("VAULT_SINGLE_DOOR") for env in programs.envs if env.get("VAULT_BARE_DIR")] == [None]


def test_a_failed_redeploy_keeps_the_compose_file_that_worked(tmp_path):
    engine, vault = _install(tmp_path)
    _deploy(engine, vault, tmp_path, Programs(), only="administration")
    compose = engine / "deploy" / "spaces" / "administration" / "docker-compose.yml"
    worked = compose.read_bytes()
    registry = vault / space_units.REGISTRY_RELATIVE
    registry.write_text(registry.read_text(encoding="utf-8").replace("8788", "8790"), encoding="utf-8")

    with pytest.raises(vault_mcp.DeployError):
        _deploy(engine, vault, tmp_path, Programs(), only="administration", answers=False)

    assert compose.read_bytes() == worked


def _entry(name: str, repo: str, port: int, nodes: str = "all") -> str:
    return f"  {name}: {{title: T, connector: vault-{port}-{repo[:1]}, repo: '{repo}', port: {port}, nodes: {nodes}}}\n"


@pytest.mark.parametrize("registry, said", [
    ("spaces:\n" + _entry("Bad Name", "a", 1), "not a space name"),
    ("spaces:\n" + _entry("1st", "a", 1), "not a space name"),
    ("spaces:\n" + _entry("a", "../x", 1), "not a repository name"),
    ("spaces:\n" + _entry("a", "a", 1, "some"), "list of names"),
    ("spaces:\n" + _entry("a", "a", 1) + _entry("b", "b", 1), "same port"),
    ("not: a registry\n", "unknown key"),
])
def test_a_registry_that_cannot_be_trusted_deploys_nothing(tmp_path, registry, said):
    engine, vault = _install(tmp_path, registry=registry)
    programs = Programs()

    with pytest.raises(vault_mcp.DeployError, match=said):
        _deploy(engine, vault, tmp_path, programs)

    assert programs.calls == [] and not (engine / "deploy" / "spaces").exists()


def test_without_a_registry_the_single_instance_is_deployed_as_before(tmp_path, monkeypatch):
    engine, vault = _install(tmp_path)
    (vault / space_units.REGISTRY_RELATIVE).unlink()
    asked = []
    monkeypatch.setattr(vault_mcp, "deploy", lambda root, **options: asked.append((root, sorted(options))))

    space_deploy.deploy_installed(engine, vault, out=print)

    assert asked == [(engine, ["out"])]
    assert not (engine / "deploy" / "spaces").exists()


def _command(tmp_path: Path, monkeypatch, capsys, *argv: str) -> tuple[int, dict]:
    from nexgen_core import roles
    from nexgen_core.cli import deploy_cmds, main

    engine, vault = tmp_path / "engine", tmp_path / "vault"
    monkeypatch.setattr(deploy_cmds, "resolve_engine_root", lambda *a, **k: engine)
    monkeypatch.setattr(deploy_cmds, "resolve_vault_data", lambda *a, **k: vault)
    monkeypatch.setattr(roles, "declared_role", lambda **k: roles.SERVER_ROLE)
    code = main(["deploy", "vault-mcp", *argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def test_the_dry_run_lists_every_instance_and_writes_nothing(tmp_path, monkeypatch, capsys):
    engine, _vault_dir = _install(tmp_path)
    before = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))

    code, answer = _command(tmp_path, monkeypatch, capsys, "--dry-run")

    assert code == 0 and answer["dry_run"] and answer["changed"] is False
    assert [(s["space"], s["port"], s["token_variable"]) for s in answer["spaces"]] == [
        ("common", 8787, "VAULT_LIBRARY_TOKEN"), ("administration", 8788, "VAULT_ADMINISTRATION_TOKEN"),
        ("client-nda", 8789, "VAULT_CLIENT_NDA_TOKEN")]
    assert sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*")) == before


def test_an_unknown_space_is_a_json_failure_with_a_remedy(tmp_path, monkeypatch, capsys):
    _install(tmp_path)

    code, answer = _command(tmp_path, monkeypatch, capsys, "--space", "ghost")

    assert code != 0 and answer["ok"] is False and "ghost" in answer["error"] and answer["remedy"]
