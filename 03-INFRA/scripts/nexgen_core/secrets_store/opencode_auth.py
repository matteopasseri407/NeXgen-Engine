"""Keys OpenCode reads from its own credential files, kept equal to the store.

OpenCode does not read the environment for provider keys: it reads `auth.json` (version 1) or its own credential
database (version 2, reached through `opencode auth export | logout | import`). The names that map to a provider are
the ones the doctor already compares (`OPENCODE_PROVIDER_ENV`); every other entry in those files, OAuth state
included, is left alone. A retired key is removed from both.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from nexgen_core.files import atomic_write_text
from nexgen_core.paths import resolve_home
from nexgen_core.processes import no_window_kwargs
from nexgen_core.secrets_store import store

_TIMEOUT = 60

# The installer reaches this module before the engine's environment exists: standard library only, so the
# map lives here and the doctor imports it.
#: secrets.env name -> OpenCode provider whose key must match it.
OPENCODE_PROVIDER_ENV = {
    "DEEPSEEK_API_KEY": "deepseek",
    "NVIDIA_API_KEY": "nvidia",
    "OPENCODE_GO_API_KEY": "opencode-go",
    "OPENCODE_ZEN_API_KEY": "opencode",
}


def auth_path() -> Path:
    """The file OpenCode rewrites: the XDG path first, then %LOCALAPPDATA% when only that one exists."""
    override = os.environ.get("OPENCODE_AUTH_JSON")
    if override:
        return Path(override)
    candidates = [resolve_home() / ".local" / "share" / "opencode" / "auth.json"]
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        candidates.append(Path(os.environ["LOCALAPPDATA"]) / "opencode" / "auth.json")
    return next((c for c in candidates if c.is_file()), candidates[0])


def provider_keys(payload: dict) -> dict[str, str]:
    """The key each OpenCode provider must hold, from the shared store; a retired value is never handed out."""
    shared, retired = payload.get("shared", {}), store.retired_fingerprints(payload)
    keys = {provider: shared[name] for name, provider in OPENCODE_PROVIDER_ENV.items() if shared.get(name)}
    if "opencode-go" in keys and "opencode" not in keys:
        keys["opencode"] = keys["opencode-go"]
    return {p: k for p, k in keys.items() if store.fingerprint(k) not in retired}


def write_auth_json(payload: dict) -> str:
    """Bring `auth.json` to the stored keys; returns a short note, with no value in it."""
    path = auth_path()
    current: dict = {}
    if path.is_file():
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):  # nexgen: allow reason="an unreadable auth.json is rebuilt from the store, other entries are lost only if it was already broken"
            current = {}
    retired = store.retired_fingerprints(payload)
    purged = [p for p, e in current.items()
              if isinstance(e, dict) and isinstance(e.get("key"), str) and store.fingerprint(e["key"]) in retired]
    for provider in purged:
        del current[provider]
    keys = provider_keys(payload)
    for provider, key in keys.items():
        current[provider] = {"type": "api", "key": key}
    if keys or purged:
        atomic_write_text(path, json.dumps(current, ensure_ascii=False, indent=2) + "\n", preserve_mode=False)
        path.chmod(0o600)
    return f"opencode auth.json: {len(keys)} provider keys written" + (f", {len(purged)} retired removed" if purged else "")


def _opencode(binary: str, args: list[str], stdin_text: str = ""):
    """Run `opencode auth ...`; None when it cannot run. Its exit code is not trusted, a fresh export decides."""
    try:
        return subprocess.run([binary, "auth", *args], input=stdin_text, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=_TIMEOUT, check=False, **no_window_kwargs())
    except (OSError, subprocess.SubprocessError):  # nexgen: allow reason="an OpenCode that cannot run is reported as skipped, never as a failure of the store"
        return None


def _export(binary: str) -> list[dict] | None:
    proc = _opencode(binary, ["export"])
    if proc is None or proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout)
    except ValueError:  # nexgen: allow reason="an export that is not JSON is treated as no export: the sync is skipped, not guessed"
        return None
    return data if isinstance(data, list) else None


def _keyed(creds: list[dict], integration: str | None = None) -> list[dict]:
    out = []
    for c in creds:
        value = c.get("value") if isinstance(c, dict) else None
        if isinstance(value, dict) and value.get("type") == "key" and isinstance(value.get("key"), str) \
                and (integration is None or c.get("integrationID") == integration):
            out.append(c)
    return out


def plan(creds: list[dict], desired: dict[str, str], retired: set[str]) -> tuple[list[tuple[str, str]], list[dict]]:
    """What turns OpenCode's store into exactly the stored keys: (credentials to log out, credentials to import)."""
    remove: list[tuple[str, str]] = []
    imports: list[dict] = []
    for integration, key in desired.items():
        keyed = _keyed(creds, integration)
        match = next((c for c in keyed if c["value"]["key"] == key), None)
        remove += [(integration, c["id"]) for c in keyed if c is not match]
        if match is None:
            new_id = keyed[0]["id"] if keyed else "cred_nexgen_" + re.sub(r"[^A-Za-z0-9]", "_", integration)
            imports.append({"id": new_id, "integrationID": integration, "label": "API key", "active": True,
                            "value": {"type": "key", "key": key}})
    remove += [(c["integrationID"], c["id"]) for c in _keyed(creds)
               if c.get("integrationID") not in desired and store.fingerprint(c["value"]["key"]) in retired]
    return remove, imports


def sync_credential_store(payload: dict) -> str:
    """Align OpenCode 2's own database with the store through its CLI; a note says what happened."""
    binary = shutil.which("opencode")
    if not binary:
        return "opencode credential store: no opencode program, skipped"
    creds = _export(binary)
    if creds is None:
        return "opencode credential store: 'opencode auth export' unavailable, skipped"
    remove, imports = plan(creds, provider_keys(payload), store.retired_fingerprints(payload))
    for integration, cred_id in remove:
        _opencode(binary, ["logout", integration, cred_id])
    if imports:
        _opencode(binary, ["import"], json.dumps(imports))
    if not remove and not imports:
        return "opencode credential store: aligned"
    return f"opencode credential store: {len(remove)} removed, {len(imports)} written"
