"""A company of the spaces tests: a Vault with the shipped MCP manifest, a fake home and a computer name."""
from __future__ import annotations

import shutil
from pathlib import Path

from nexgen_core import i18n, modules

ENGINE = Path(__file__).resolve().parents[2]
EXAMPLE = ENGINE / "agent-universal-layer" / "mcp" / "spaces.yaml.example"
MANIFEST = ENGINE / "agent-universal-layer" / "mcp" / "manifest.yaml"
VARIABLES = tuple(f"VAULT_{space}_{kind}" for space in ("LIBRARY", "ADMINISTRATION", "CLIENT_NDA")
                  for kind in ("URL", "TOKEN"))


def company(tmp_path: Path, monkeypatch, *, registry: str | None = None, computer: str = "office-1") -> Path:
    """Point the engine at a scratch home and Vault; returns the folder of the MCP manifest."""
    home = tmp_path / "home"
    vault = tmp_path / "vault"
    mcp = vault / "03-INFRA" / "agent-universal-layer" / "mcp"
    mcp.mkdir(parents=True)
    home.mkdir()
    shutil.copy(MANIFEST, mcp / "manifest.yaml")
    if registry is not None:
        (mcp / "spaces.yaml").write_bytes(registry.encode("utf-8"))
    for name in ("HOME", "USERPROFILE", "NEXGEN_HOME"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("AGENT_VAULT_DATA", str(vault))
    monkeypatch.setenv("AGENT_ENGINE_ROOT", str(ENGINE))
    monkeypatch.setenv("NEXGEN_SECRETS_ENV", str(tmp_path / "secrets.env"))
    for name in VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(modules, "current_host", lambda: computer)
    i18n.set_language("en")
    return mcp
