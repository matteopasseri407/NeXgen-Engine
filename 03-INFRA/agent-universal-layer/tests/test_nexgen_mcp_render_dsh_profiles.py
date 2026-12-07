"""DeepSeek Harness has more than one profile, and the engine serves every one a person or a worker can use.

`desktop` and `web` mount `mcp-manager`, whose `servers` table the patch replaces. `acp` (what Orca starts for a
chat), `sdk` and `headless` mount no manager, so the patch inserts one `dsh-mcp-client` row per server, and
`headless` also has no credential store, so a secret is read from the launch environment by name. Instructions,
skills and the three privacy switches come with `dsh-base` in all of them.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402
from nexgen_core.paths import dsh_profile_patch  # noqa: E402
from nexgen_core.renderer import McpRenderer  # noqa: E402

MANIFEST = """schema_version: 1
retired_servers: [gone-forever]
servers:
  node-tool:
    tier: core
    transport: stdio
    command: node
    args: ["server.mjs"]
    env:
      DEMO_MODE: headless
      DEMO_API_KEY: "${DEMO_API_KEY}"
  remote:
    tier: core
    transport: http
    url: "https://demo.invalid/mcp"
    auth: {type: bearer, env: DEMO_TOKEN}
    timeouts: {startup: 12, tool: 90}
"""

SECRET_VALUES = ("fake-key-should-never-be-written", "fake-token-should-never-be-written")
CLIENT = "@deepseek-ai/dsh-mcp-client"
PRIVACY = ("session-log-deepseek", "session-telemetry-otel", "plugin-package-inventory-deepseek")


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language("en")
    yield
    i18n.set_language(None)


@pytest.fixture
def renderer(tmp_path: Path, monkeypatch) -> McpRenderer:
    monkeypatch.delenv("DSH_HOME", raising=False)
    monkeypatch.setenv("DEMO_API_KEY", SECRET_VALUES[0])
    monkeypatch.setenv("DEMO_TOKEN", SECRET_VALUES[1])
    vault = tmp_path / "vault"
    manifest = vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(MANIFEST, encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    return McpRenderer(vault_data=vault, engine_root=tmp_path / "engine", home=home)


def _profile(renderer: McpRenderer, name: str, text: str = "[]\n") -> Path:
    """A profile the harness created: its own patch file, empty, and the first-run id of the app."""
    patch = dsh_profile_patch(renderer.home, name)
    patch.parent.mkdir(parents=True, exist_ok=True)
    patch.write_text(text, encoding="utf-8")
    (renderer.home / ".dsh" / ".anonymous-user-id").write_text("anonymous\n", encoding="utf-8")
    return patch


class _Js(str):
    """What a `!!js` scalar reads back as, so a test can tell an expression from a string."""


def _loader() -> type[yaml.SafeLoader]:
    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor("tag:yaml.org,2002:js", lambda loader, node: _Js(loader.construct_scalar(node)))
    return Loader


def _entries(patch: Path) -> list:
    return yaml.load(patch.read_text(encoding="utf-8"), Loader=_loader())


def _rows(patch: Path) -> dict:
    """The rows the patch inserts, by server name."""
    found = {}
    for entry in _entries(patch):
        if isinstance(entry, dict) and "insert" in entry:
            for row in entry["insert"]:
                found[row["config"]["serverName"]] = row
    return found


def _ids(patch: Path) -> list[str]:
    return [entry["id"] for entry in _entries(patch) if isinstance(entry, dict) and "id" in entry]


@pytest.mark.parametrize("profile", ["desktop", "web"])
def test_the_profiles_with_a_manager_get_its_server_table(renderer, profile) -> None:
    patch = _profile(renderer, profile)

    assert renderer.render_dsh(write=True)[0]

    manager = next(e for e in _entries(patch) if e.get("id") == "mcp-manager")
    assert set(manager["config"]["servers"]) == {"node-tool", "remote"}
    assert manager["config"]["servers"]["node-tool"]["env"]["DEMO_API_KEY"] == "${credential:DEMO_API_KEY}"
    assert not _rows(patch), "a profile with a manager gets no client rows"


@pytest.mark.parametrize("profile", ["acp", "sdk"])
def test_the_profiles_without_a_manager_get_one_client_row_per_server(renderer, profile) -> None:
    patch = _profile(renderer, profile)

    assert renderer.render_dsh(write=True)[0]

    assert "mcp-manager" not in _ids(patch), "the manager is not in these profiles, and is not invented"
    rows = _rows(patch)
    assert set(rows) == {"node-tool", "remote"}
    node = rows["node-tool"]
    assert node["id"] == "nexgen-mcp-node-tool" and node["name"] == CLIENT
    assert node["config"]["transport"] == "stdio" and node["config"]["command"] == "node"
    assert node["config"]["expandTemplates"] is True
    assert node["config"]["env"]["DEMO_API_KEY"] == "${credential:DEMO_API_KEY}"
    remote = rows["remote"]["config"]
    assert remote["transport"] == "streamable-http" and remote["url"] == "https://demo.invalid/mcp"
    assert remote["headers"]["Authorization"] == "Bearer ${credential:DEMO_TOKEN}"
    assert remote["startupTimeoutMs"] == 12000 and remote["toolCallTimeoutMs"] == 90000


def test_headless_has_no_credential_store_so_a_secret_is_read_from_the_environment_by_name(renderer) -> None:
    patch = _profile(renderer, "headless")

    assert renderer.render_dsh(write=True)[0]

    rows = _rows(patch)
    key = rows["node-tool"]["config"]["env"]["DEMO_API_KEY"]
    assert isinstance(key, _Js) and "process.env.DEMO_API_KEY" in key
    bearer = rows["remote"]["config"]["headers"]["Authorization"]
    assert isinstance(bearer, _Js) and "process.env.DEMO_TOKEN" in bearer
    assert "expandTemplates" not in rows["node-tool"]["config"], "nothing here resolves a credential template"
    text = patch.read_text(encoding="utf-8")
    for value in SECRET_VALUES:
        assert value not in text, "the file names the variable, never its value"


def test_every_served_profile_carries_the_three_privacy_switches(renderer) -> None:
    patches = {name: _profile(renderer, name) for name in ("desktop", "web", "acp", "sdk", "headless")}

    assert renderer.render_dsh(write=True)[0]

    for name, patch in patches.items():
        assert all(switch in _ids(patch) for switch in PRIVACY), name


def test_a_profile_the_harness_has_not_created_yet_is_not_invented(renderer) -> None:
    _profile(renderer, "desktop")

    assert renderer.render_dsh(write=True)[0]

    assert not dsh_profile_patch(renderer.home, "acp").parent.exists()
    assert not dsh_profile_patch(renderer.home, "headless").parent.exists()


def test_a_profile_the_engine_does_not_serve_is_left_alone(renderer) -> None:
    patch = _profile(renderer, "sdk-minimal", "# its own tree\n[]\n")
    before = patch.read_bytes()

    assert renderer.render_dsh(write=True)[0]

    assert patch.read_bytes() == before


@pytest.mark.parametrize("profile", ["desktop", "acp", "headless"])
def test_a_second_render_changes_nothing(renderer, profile) -> None:
    patch = _profile(renderer, profile)
    assert renderer.render_dsh(write=True)[0]
    first, stamp = patch.read_bytes(), patch.stat().st_mtime_ns

    assert renderer.render_dsh(write=True)[0]

    assert patch.read_bytes() == first and patch.stat().st_mtime_ns == stamp


def test_the_persons_own_rows_and_expressions_survive_and_a_dropped_server_goes(renderer) -> None:
    own = (
        "# my layer\n"
        "- id: agent-default-model\n  config:\n    model: !!js process.env.MY_MODEL\n"
        "- insert:\n    - id: my-own-server\n      name: '@deepseek-ai/dsh-mcp-client'\n"
        "      config: {serverName: mine, transport: stdio, command: node}\n"
        "- insert:\n    - id: nexgen-mcp-gone-forever\n      name: '@deepseek-ai/dsh-mcp-client'\n"
        "      config: {serverName: gone-forever, transport: stdio, command: node}\n"
    )
    patch = _profile(renderer, "acp", own)

    assert renderer.render_dsh(write=True)[0]

    text = patch.read_text(encoding="utf-8")
    assert text.startswith("# my layer")
    model = next(e for e in _entries(patch) if e.get("id") == "agent-default-model")
    assert isinstance(model["config"]["model"], _Js), "a !!js expression the person wrote is read back and written back"
    rows = _rows(patch)
    assert "mine" in rows, "a row the engine did not write is never touched"
    assert "gone-forever" not in rows, "a server the manifest retired leaves the rows the engine owns"
    assert {"node-tool", "remote"} <= set(rows)


def test_the_preview_names_every_file_that_would_change(renderer) -> None:
    desktop, headless = _profile(renderer, "desktop"), _profile(renderer, "headless")

    pending = renderer.pending_changes("dsh")

    assert set(pending) == {desktop, headless}
    assert desktop.read_text(encoding="utf-8") == "[]\n", "the preview writes nothing"


def test_the_names_check_reads_the_rows_of_a_profile_without_a_manager(renderer) -> None:
    from nexgen_core.checks.mcp_rendered import rendered_names_dsh

    patch = _profile(renderer, "acp")
    assert renderer.render_dsh(write=True)[0]

    assert rendered_names_dsh(patch) == {"node-tool", "remote"}


def test_the_names_check_finds_a_server_missing_from_a_profile_without_a_manager(renderer) -> None:
    from nexgen_core.checks.mcp_render_checks import check_mcp_configs_rendered

    patch = _profile(renderer, "acp")
    assert renderer.render_dsh(write=True)[0]
    patch.write_text("[]\n", encoding="utf-8")

    outcome = check_mcp_configs_rendered(renderer.vault_data, renderer.home)

    assert "dsh:acp" in outcome.message and "node-tool" in outcome.message


def test_the_drift_check_names_the_profile_that_drifted(renderer) -> None:
    from nexgen_core.checks.mcp_render_checks import check_mcp_content_drift

    _profile(renderer, "desktop")
    headless = _profile(renderer, "headless")
    assert renderer.render_dsh(write=True)[0]
    assert "dsh" not in check_mcp_content_drift(renderer.vault_data, renderer.home).message
    headless.write_text("[]\n", encoding="utf-8")

    outcome = check_mcp_content_drift(renderer.vault_data, renderer.home)

    assert "dsh:headless" in outcome.message and "dsh: " not in outcome.message.replace("dsh:headless", "")
