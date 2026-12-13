"""Translate live MCP entries into safe manifest stubs without writing files."""
from __future__ import annotations


def _adopt_claude(cli, spec, args, bearer):
    """Read the Claude and OpenCode HTTP or stdio representation."""
    entry = {}
    if spec.get("type") == "http" or "url" in spec:
        entry["transport"] = "http"
        entry["url"] = spec.get("url")
        var = bearer((spec.get("headers") or {}).get("Authorization"))
        if var:
            entry["auth"] = {"env": var}
    else:
        entry["transport"] = "stdio"
        command = spec.get("command")
        if isinstance(command, list) and command:
            entry["command"] = command[0]
            if command[1:]:
                entry["args"] = command[1:]
        else:
            entry["command"] = command
        if args:
            entry["args"] = args
        env = spec.get("env") if cli in ("claude", "claude-desktop", "openclaw", "dsh") else spec.get("environment")
        if env:
            entry["env"] = env
    return entry


def _adopt_codex(spec, args, literal_secret):
    """Read the Codex HTTP or stdio representation."""
    entry = {}
    if "url" in spec:
        entry["transport"] = "http"
        entry["url"] = spec.get("url")
        token_ref = spec.get("bearer_token_env_var")
        if token_ref:
            entry["auth"] = {"env": token_ref}
        elif spec.get("bearer_token"):
            entry["auth"] = {"env": literal_secret}
    else:
        entry["transport"] = "stdio"
        entry["command"] = spec.get("command")
        if args:
            entry["args"] = args
        if spec.get("env"):
            entry["env"] = spec["env"]
    return entry


def _adopt_antigravity(spec, args):
    """Read the Antigravity stdio or HTTP bridge representation."""
    entry = {}
    args = args or []
    bridged = spec.get("command") in ("node", "node.exe") and any("mcp-http-bridge" in str(a) for a in args)
    if bridged:
        entry["transport"] = "http"
        if len(args) >= 3:
            entry["url"] = args[1]
            entry["auth"] = {"env": args[2]}
    else:
        entry["transport"] = "stdio"
        entry["command"] = spec.get("command")
        if args:
            entry["args"] = args
        if spec.get("env"):
            entry["env"] = spec["env"]
    return entry


def adopt_entry(cli, spec, bearer, scrub, literal_secret):
    """Translate one entry, scrub it, then set its manifest targets."""
    entry = {}
    args = spec.get("args")
    if cli in ("claude", "claude-desktop", "opencode", "openclaw", "dsh"):
        entry = _adopt_claude(cli, spec, args, bearer)
    elif cli == "codex":
        entry = _adopt_codex(spec, args, literal_secret)
    elif cli == "antigravity":
        entry = _adopt_antigravity(spec, args)
    entry = scrub(entry)
    entry["targets"] = ["claude"] if cli == "claude-desktop" else [cli]
    return entry


def validate_stub_entry(name, entry, regex):
    """Reject unsafe names and values before a stub is shown or written."""
    if not regex.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", name):
        return f"server name {name!r} is not a safe manifest key"
    transport = entry.get("transport")
    if transport not in ("stdio", "http"):
        return f"{name}: unknown transport {transport!r}"
    url = entry.get("url")
    if transport == "http":
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            return f"{name}: http transport requires an http(s) URL, got {url!r}"
    command = entry.get("command")
    if transport == "stdio":
        if not isinstance(command, str) or not command.strip():
            return f"{name}: stdio transport requires a non-empty command string"
        if "\n" in command:
            return f"{name}: command carries a newline"
    for arg in entry.get("args") or []:
        if not isinstance(arg, str) or "\n" in arg:
            return f"{name}: args must be single-line strings"
    env = entry.get("env")
    if env is not None:
        if not isinstance(env, dict):
            return f"{name}: env must be a map"
        for key, value in env.items():
            if not isinstance(key, str) or not isinstance(value, str) or "\n" in value:
                return f"{name}: env must map names to single-line strings"
    auth = entry.get("auth")
    if auth is not None and not (isinstance(auth, dict) and isinstance(auth.get("env"), str)):
        return f"{name}: auth must reference an environment variable name"
    return None
