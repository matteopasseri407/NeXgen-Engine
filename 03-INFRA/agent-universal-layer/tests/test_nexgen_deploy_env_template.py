"""Every variable the deploy scripts or compose files insist on is in the .env template.

A new customer copies `.env.example` to `.env` and runs `bootstrap-vps.sh`. A variable the scripts demand
(`${VAR:?...}` in a compose file, or pinned by `ensure_env_secret` / `ensure_env_value`) that the template does
not carry as an assignment line leaves that person guessing. Only the template is read, never a real `.env`.
"""
from __future__ import annotations

import re
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
REQUIRED_IN_COMPOSE = re.compile(r"\$\{([A-Z][A-Z0-9_]*):\?")
ENSURED_BY_SCRIPT = re.compile(r"^\s*ensure_env_(?:secret|value)\s+([A-Z][A-Z0-9_]*)\b", re.M)


def _template_assignments() -> set[str]:
    text = (DEPLOY / ".env.example").read_text(encoding="utf-8")
    return set(re.findall(r"^([A-Z][A-Z0-9_]*)=", text, re.M))


def _demanded() -> dict[str, str]:
    found: dict[str, str] = {}
    for compose in DEPLOY.glob("*/docker-compose.yml"):
        active = [line for line in compose.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#")]
        for name in REQUIRED_IN_COMPOSE.findall(" ".join(active)):
            found.setdefault(name, f"{compose.parent.name}/docker-compose.yml")
    for script in DEPLOY.glob("*.sh"):
        for name in ENSURED_BY_SCRIPT.findall(script.read_text(encoding="utf-8")):
            found.setdefault(name, script.name)
    return found


def test_the_template_carries_every_variable_the_deploy_demands() -> None:
    demanded = _demanded()
    assert {"VAULT_MCP_UID", "VAULT_MCP_GID", "VAULT_LIBRARY_TOKEN", "N8N_ENCRYPTION_KEY"} <= set(demanded)
    missing = {name: where for name, where in demanded.items() if name not in _template_assignments()}
    assert missing == {}, f"add these to deploy/.env.example (blank when the bootstrap fills them): {missing}"
