#!/usr/bin/env python3
"""The notes server on this computer, over stdio: what an assistant starts in the minimal form.

One job: call the server in `deploy/vault-mcp` on the Git folder of the Vault, without
changing its code. The tools, the write lock and the commits are the ones a remote server
uses, so several assistants write through the same door. Every commit names this computer
and, in its `Agent:` line, the program that said it was calling.
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import platform
import re
import secrets
import subprocess
import sys
from pathlib import Path

#: `03-INFRA`: this file is `03-INFRA/scripts/nexgen_core/memory/serve.py`.
ENGINE_ROOT = Path(__file__).resolve().parents[3]
SERVER_SOURCE = ENGINE_ROOT / "deploy" / "vault-mcp" / "src"
AUTHOR = "NeXgen memory"


def computer_id() -> str:
    """This computer's name in the letters the server accepts for a client."""
    cleaned = re.sub(r"[^a-z0-9._-]+", "-", platform.node().lower()).strip("-._")
    return cleaned[:64] or "this-computer"


def git_dir(vault: Path) -> Path:
    if str(ENGINE_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(ENGINE_ROOT / "scripts"))  # a wheel's installed package still wins over this folder
    from nexgen_core.processes import no_window_kwargs

    done = subprocess.run(
        ["git", "-C", str(vault), "rev-parse", "--absolute-git-dir"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False,
        stdin=subprocess.DEVNULL, **no_window_kwargs(),
    )
    if done.returncode != 0:
        raise SystemExit(f"the memory folder is not a Git repository: {vault}. Run: git -C {vault} init")
    return Path(done.stdout.strip())


def environment(vault: Path) -> dict[str, str]:
    """Everything the server reads from its environment, set here so nothing of the shell leaks into it.

    It refuses to write without a token; over stdio nobody ever presents one, so it is made up
    for this run and kept nowhere.
    """
    return {
        "VAULT_ROOT": str(vault), "VAULT_GIT_DIR": str(git_dir(vault)), "VAULT_WRITE_ENABLED": "true",
        "VAULT_TOKEN": secrets.token_hex(32), "VAULT_GIT_AUTHOR_NAME": AUTHOR,
        "VAULT_GIT_AUTHOR_EMAIL": "memory@localhost", "VAULT_MCP_CLIENTS_FILE": "",
        "SEMANTIC_ENABLED": "false", "INCLUDE_PATH_PREFIXES": "",
    }


def _identify():
    """Records on every write which program asked for it, as that program declared itself."""
    from vault_mcp_server.clients import LEGACY_CLIENT, Identity, sanitize_agent_label, serving

    client = dataclasses.replace(LEGACY_CLIENT, id=computer_id())

    async def middleware(ctx, call_next):
        params = ctx.session.client_params
        info = getattr(params, "client_info", None)
        with serving(Identity(client, sanitize_agent_label(getattr(info, "name", None)))):
            return await call_next(ctx)

    return middleware


def build(vault: Path):
    """The server object, ready to run."""
    if not SERVER_SOURCE.is_dir():
        raise SystemExit(f"the notes server is not part of this installation: {SERVER_SOURCE} is missing")
    os.environ.update(environment(vault))
    sys.path.insert(0, str(SERVER_SOURCE))
    from vault_mcp_server.config import Settings
    from vault_mcp_server.server import create_server

    server, _ = create_server(Settings.from_env())
    server._lowlevel_server.middleware.append(_identify())  # noqa: SLF001 - the SDK offers no public hook on MCPServer
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nexgen-memory-serve")
    parser.add_argument("--vault", required=True)
    args = parser.parse_args(argv)
    build(Path(args.vault).expanduser().resolve()).run("stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
