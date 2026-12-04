"""The setup refuses to copy an MCP URL that ends on the bare `/mcp` path.

A Vault server publishes its endpoint on `/mcp-<token>`. The gateway's
`VAULT_LIBRARY_URL` was copied from the setup's own environment without a look,
so it kept `http://127.0.0.1:8081/mcp` and every call answered 404. The writer
must refuse exactly that shape, say so in one Italian line that names the
variable and the file to correct, and write every other value as before.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402 - sys.path shim
from nexgen_core.openclaw.setup_service_env import write_gateway_service_env  # noqa: E402 - sys.path shim


@dataclass
class FakeSetup:
    """The two fields the writer reads, and the words it says."""

    state_dir: Path
    env: dict[str, str]
    config_path: Path
    said: list[str]

    def out(self, line: str) -> None:
        self.said.append(line)


def _setup(tmp_path: Path, env: dict[str, str]) -> FakeSetup:
    state = tmp_path / ".openclaw"
    state.mkdir()
    config = state / "openclaw.json"
    config.write_text("{}", encoding="utf-8")
    return FakeSetup(state_dir=state, env=env, config_path=config, said=[])


#: A mounted server whose URL and token are references, the shape the renderer writes.
MOUNTED = {"mcp": {"servers": {"vault-library": {"env": {
    "URL": "${VAULT_LIBRARY_URL}", "TOKEN": "${VAULT_LIBRARY_TOKEN}",
}}}}}


@pytest.mark.parametrize("url", ["http://127.0.0.1:8081/mcp", "http://127.0.0.1:8081/mcp/"])
def test_a_bare_mcp_url_is_not_written_and_is_named(tmp_path, url):
    setup = _setup(tmp_path, {"VAULT_LIBRARY_URL": url, "VAULT_LIBRARY_TOKEN": "resta"})

    written = write_gateway_service_env(setup, MOUNTED).read_text(encoding="utf-8")

    assert "VAULT_LIBRARY_URL" not in written
    # Every other value is written as before.
    assert 'VAULT_LIBRARY_TOKEN="resta"' in written
    line = next(line for line in setup.said if "VAULT_LIBRARY_URL" in line)
    assert "90-nexgen.conf" in line
    assert url not in line


def test_a_url_with_the_published_path_is_written(tmp_path):
    url = "http://127.0.0.1:8081/mcp-2e9a17c0ee5fa87bad515a1436ef133b"
    setup = _setup(tmp_path, {"VAULT_LIBRARY_URL": url, "VAULT_LIBRARY_TOKEN": "resta"})

    written = write_gateway_service_env(setup, MOUNTED).read_text(encoding="utf-8")

    assert f'VAULT_LIBRARY_URL="{url}"' in written
    assert all("VAULT_LIBRARY_URL" not in line for line in setup.said), setup.said


def test_a_third_party_server_on_the_bare_mcp_path_is_written(tmp_path):
    """Other servers may publish on `/mcp`: only the token-path variables are guarded."""
    url = "https://example.com/mcp"
    setup = _setup(tmp_path, {"OTHER_MCP_URL": url})
    config = {"mcp": {"servers": {"third-party": {"env": {"URL": "${OTHER_MCP_URL}"}}}}}

    written = write_gateway_service_env(setup, config).read_text(encoding="utf-8")

    assert f'OTHER_MCP_URL="{url}"' in written
    assert all("OTHER_MCP_URL" not in line for line in setup.said), setup.said


def test_the_refusal_line_is_italian_when_the_machine_reads_italian(tmp_path):
    setup = _setup(tmp_path, {"VAULT_LIBRARY_URL": "http://127.0.0.1:8081/mcp"})
    i18n.set_language("it")
    try:
        write_gateway_service_env(setup, MOUNTED)
    finally:
        i18n.set_language(None)

    line = next(line for line in setup.said if "VAULT_LIBRARY_URL" in line)
    assert "non è stato scritto" in line


def test_the_systemd_copy_never_receives_the_bare_url(tmp_path):
    """The unit's copy is written by the same rule; a stale good value stays, a bad one is not added."""
    setup = _setup(tmp_path, {"VAULT_LIBRARY_URL": "http://127.0.0.1:8081/mcp", "VAULT_LIBRARY_TOKEN": "resta"})
    copy = setup.state_dir / "gateway.systemd.env"
    copy.write_text('VAULT_LIBRARY_TOKEN="vecchio"\n', encoding="utf-8")

    write_gateway_service_env(setup, MOUNTED)

    written = copy.read_text(encoding="utf-8")
    assert "VAULT_LIBRARY_URL" not in written
    assert 'VAULT_LIBRARY_TOKEN="resta"' in written
