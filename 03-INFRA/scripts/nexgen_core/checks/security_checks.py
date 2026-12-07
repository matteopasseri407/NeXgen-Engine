"""Bootstrap integrity and env secrets checks (ported from the release)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from nexgen_core.config import load_mcp_manifest
from nexgen_core.deposit_env import read_deposit
from nexgen_core.i18n import t
from nexgen_core.mcp_placement import CLIS, DIRECT, place
from nexgen_core.paths import resolve_home
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.tools.required_rules import DEFAULT_RULES, missing_signatures


def check_engine_rules_newer(vault_data: Path, engine_root: Path | None = None) -> CheckOutcome:
    """Names the rules this engine ships that the Vault's own AGENTS.md does not have yet.

    The Vault's AGENTS.md is the person's file: the engine never rewrites it, and the check above
    reads the Vault's copy of `required-rules.txt` first, so a Vault cloned before a rule existed
    stays green. A signature the engine ships, the Vault's own list lacks and the Vault's
    AGENTS.md does not contain is a rule this machine has never received. Read-only; a WARN, not
    drift, because nothing was lost.
    """
    from nexgen_core.paths import resolve_engine_root
    from nexgen_core.tools.required_rules import load_signatures

    instructions = Path("agent-universal-layer") / "instructions"
    canon = vault_data / "03-INFRA" / instructions / "AGENTS.md"
    own_rules = vault_data / "03-INFRA" / instructions / "required-rules.txt"
    shipped = (engine_root or resolve_engine_root()) / instructions / "required-rules.txt"
    if not (canon.is_file() and shipped.is_file()):
        return CheckOutcome(
            id="bootstrap.rules_newer",
            severity=Severity.UNDETERMINED,
            message=t("Could not compare the Vault's AGENTS.md with the rules this engine ships."),
        )
    try:
        text = canon.read_text(encoding="utf-8")
        known = set(load_signatures(own_rules)) if own_rules.is_file() else set()
        new = [sig for sig in load_signatures(shipped) if sig not in known and sig not in text]
    except OSError as exc:
        return CheckOutcome(
            id="bootstrap.rules_newer",
            severity=Severity.UNDETERMINED,
            message=t("Could not read the bootstrap or the rules: {error}", error=exc),
        )
    if not new:
        return CheckOutcome(
            id="bootstrap.rules_newer",
            severity=Severity.OK,
            message=t("The Vault's AGENTS.md has every rule this engine ships."),
        )
    return CheckOutcome(
        id="bootstrap.rules_newer",
        severity=Severity.WARN,
        message=t(
            "{count} rule(s) this engine ships are missing from your Vault's AGENTS.md: it keeps its own copy.",
            count=len(new),
        ),
        action=_take_the_core(canon, shipped, vault_data),
        detail=", ".join(new),
    )


def _take_the_core(canon: Path, shipped: Path, vault_data: Path) -> str:
    """The one command that takes the engine's new core and keeps the person's own file beside it.

    The engine never rewrites the person's AGENTS.md, so the remedy is a copy they run: their file is
    saved as `AGENTS.before-core.md` first, then the engine's core and its rule list replace it, and
    their own lines go back in by hand. A manifest that does not declare the skills the core names
    gets one more sentence, because the core points at skills the machine would not have.
    """
    own_rules = canon.with_name("required-rules.txt")
    saved = canon.with_name("AGENTS.before-core.md")
    shipped_rules = shipped
    shipped_agents = shipped.with_name("AGENTS.md")
    if sys.platform == "win32":
        command = (
            f'Copy-Item "{canon}" "{saved}"; Copy-Item "{shipped_agents}" "{canon}"; '
            f'Copy-Item "{shipped_rules}" "{own_rules}"'
        )
    else:
        command = (
            f'cp "{canon}" "{saved}" && cp "{shipped_agents}" "{canon}" && cp "{shipped_rules}" "{own_rules}"'
        )
    action = t(
        "Take the engine's new core and keep your own file beside it: {command}  Then put your own lines "
        "from AGENTS.before-core.md back into AGENTS.md and run nexgen doctor. The engine never rewrites "
        "your file.",
        command=command,
    )
    manifest = vault_data / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml"
    core_skills = shipped.parent.parent / "skills" / "skills.manifest.yaml.example"
    try:
        missing = manifest.is_file() and core_skills.is_file() and "nexgen-working-style" not in manifest.read_text(
            encoding="utf-8"
        )
    except OSError:
        missing = False
    if missing:
        action += " " + t(
            "The core names skills your skills.manifest.yaml does not declare yet: copy the nexgen-working-style, "
            "nexgen-orchestrate, nexgen-browser-and-web, nexgen-layer-sync, vault-write-rules and nexgen-secrets "
            "entries from skills.manifest.yaml.example, then run nexgen sync."
        )
    return action


def check_required_rules(vault_data: Path, engine_root: Path | None = None) -> CheckOutcome:
    """The AGENTS.md bootstrap must not lose the mandatory invariant rules.

    Ported from the release's check_required_rules.py guard: a
    non-negotiable security rule disappearing from the bootstrap is drift,
    not a deliberate change. Read-only.
    """
    canon = vault_data / "03-INFRA" / "agent-universal-layer" / "instructions" / "AGENTS.md"
    rules_file = vault_data / "03-INFRA" / "agent-universal-layer" / "instructions" / "required-rules.txt"
    if not rules_file.is_file():
        if engine_root is not None:
            candidate = engine_root / "agent-universal-layer" / "instructions" / "required-rules.txt"
            if candidate.is_file():
                rules_file = candidate
        if not rules_file.is_file():
            from nexgen_core.paths import resolve_engine_root
            candidate = resolve_engine_root() / "agent-universal-layer" / "instructions" / "required-rules.txt"
            if candidate.is_file():
                rules_file = candidate
            else:
                if DEFAULT_RULES.is_file():
                    rules_file = DEFAULT_RULES

    if not canon.is_file():
        return CheckOutcome(
            id="bootstrap.rules_guard",
            severity=Severity.UNDETERMINED,
            message=t("The canonical AGENTS.md bootstrap is not present."),
            action=t("Check the vault structure (03-INFRA/agent-universal-layer/instructions/)."),
        )
    if not rules_file.is_file():
        return CheckOutcome(
            id="bootstrap.rules_guard",
            severity=Severity.UNDETERMINED,
            message=t("The mandatory rules file required-rules.txt is not present."),
            action=t("Restore required-rules.txt next to AGENTS.md."),
        )

    return _check_missing_rules(canon, rules_file)


def _check_missing_rules(canon: Path, rules_file: Path) -> CheckOutcome:
    try:
        missing = missing_signatures(canon, rules_file)
        if missing:
            return CheckOutcome(
                id="bootstrap.rules_guard",
                severity=Severity.BROKEN,
                message=t(
                    "{count} required invariant rule(s) missing from the AGENTS.md "
                    "bootstrap (unintended drift).",
                    count=len(missing),
                ),
                action=t("Restore the missing rules in AGENTS.md: {rules}", rules="; ".join(missing[:5])),
                detail=", ".join(missing),
            )
        return CheckOutcome(
            id="bootstrap.rules_guard",
            severity=Severity.OK,
            message=t("All mandatory invariant rules are present in AGENTS.md"),
        )
    except OSError as exc:
        return CheckOutcome(
            id="bootstrap.rules_guard",
            severity=Severity.UNDETERMINED,
            message=t("Could not read the bootstrap or the rules: {error}", error=exc),
        )


def _is_http_server(srv: object) -> bool:
    """Is this a manifest entry whose token the environment has to carry?

    `enabled: false` is a server the person switched off by hand: it is mounted
    nowhere (the renderer skips it, and so does the reference check), so a token
    it names is not missing.
    """
    if not isinstance(srv, dict) or srv.get("enabled") is False:
        return False
    return srv.get("transport") == "http" or bool(srv.get("url"))


def _environment_d_values(config_home: Path) -> dict[str, str]:
    """The variables `~/.config/environment.d/*.conf` declares, later files winning.

    systemd reads them for the user's session, and `lazy-mcp` resolves a manifest entry's
    declared credentials from the same files. A token here is one the machine hands to the
    processes it starts after login, so a shell that predates the file is not a missing token.
    Same parsing as `lazy_env.machine_environment`: `KEY=VALUE`, comments and blanks skipped,
    quotes stripped.
    """
    values: dict[str, str] = {}
    directory = config_home / "environment.d"
    try:
        files = sorted(directory.glob("*.conf"))
    except OSError:  # nexgen: allow reason="a machine with no environment.d declares no session variables, and nothing was claimed about it"
        return values
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:  # nexgen: allow reason="an unreadable session file declares nothing, and the next file still counts"
            continue
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, _, value = stripped.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value:
                values[key] = value
    return values


def _windows_environment(name: str) -> str:
    """A variable Windows keeps for the user or the machine, from the Environment keys.

    `setx` writes there and does not reach a process that is already running, so a doctor
    started from an agent, a service or an old shell is not looking at the environment the
    next login will get: without this a working machine is reported broken. Read-only.
    """
    try:
        import winreg
    except ImportError:  # nexgen: allow reason="a system without winreg has no registry to read, and nothing was claimed about it"
        return ""
    for hive, subkey in (
        (winreg.HKEY_CURRENT_USER, "Environment"),
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
    ):
        try:
            with winreg.OpenKey(hive, subkey) as key:
                value, _kind = winreg.QueryValueEx(key, name)
        except OSError:  # nexgen: allow reason="a machine without that registry key declares no variable, and nothing was claimed about it"
            continue
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _machine_gives(name: str, home: Path | None) -> bool:
    """Whether the machine hands this variable to the processes it starts from now on."""
    if os.name == "nt":
        return bool(_windows_environment(name))
    return bool(_environment_d_values(resolve_home(home) / ".config").get(name))


def _token_present(srv: dict[str, Any], env_name: str, home: Path | None) -> bool:
    """Whether one active server's bearer token is somewhere this machine gives it from."""
    if os.environ.get(env_name):
        return True
    if _machine_gives(env_name, home):
        return True
    # Behind the gateway the gateway finds the token in the secrets deposit; direct shell CLIs need os.environ.
    behind_gateway = all(place(srv, cli).kind != DIRECT for cli in CLIS)
    return behind_gateway and bool(read_deposit().get(env_name))


def check_tokens_in_env(vault_data: Path, home: Path | None = None) -> CheckOutcome:
    """Tokens for HTTP servers with bearer auth must be set in env, or where the gateway keeps them.

    Ported from the "Tokens in env" section of the release's doctor. The
    rule isn't "every token must always exist", but "a server the user has
    chosen to enable (require_env satisfied, the same way the renderer
    checks it) must have its token in env". A server that isn't enabled, by
    `require_env` or by `enabled: false`, is a choice, not an error: the
    renderer doesn't mount it at all, so its token isn't missing.

    `home` is the machine whose environment files are read: the shell that runs the
    doctor is not always the one that starts the CLIs.
    """
    manifest_path = vault_data / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    if not manifest_path.is_file():
        return CheckOutcome(
            id="env.tokens_in_env",
            severity=Severity.UNDETERMINED,
            message=t("MCP manifest missing, could not check the tokens."),
        )

    try:
        data = load_mcp_manifest(manifest_path)
    except Exception as exc:  # noqa: BLE001 - mcp.manifest_valid owns reporting a broken manifest
        return CheckOutcome(
            id="env.tokens_in_env",
            severity=Severity.UNDETERMINED,
            message=t("The MCP manifest could not be read, so the tokens were not checked ({error}).", error=type(exc).__name__),
        )
    missing = _missing_tokens(data, home)

    if missing:
        return CheckOutcome(
            id="env.tokens_in_env",
            severity=Severity.BROKEN,
            message=t(
                "Tokens required by active MCP HTTP servers are missing from the environment: {tokens}",
                tokens="; ".join(missing),
            ),
            action=t("Set the missing env vars (see 99-SECRETS / environment.d) and rerun nexgen sync."),
        )
    return CheckOutcome(
        id="env.tokens_in_env",
        severity=Severity.OK,
        message=t("All tokens for active MCP HTTP servers are present in the environment"),
    )



def _missing_tokens(data: dict[str, Any], home: Path | None) -> list[str]:
    missing: list[str] = []
    for name, srv in data.get("servers", {}).items():
        if not _is_http_server(srv):
            continue
        auth = srv.get("auth")
        if not isinstance(auth, dict) or auth.get("type") != "bearer":
            continue
        env_name = auth.get("env")
        if not env_name:
            continue
        # The server is active only if its require_env is satisfied.
        req_env = srv.get("require_env")
        if req_env and not os.environ.get(req_env):
            continue
        if _token_present(srv, env_name, home):
            continue
        missing.append(f"{name} (requires {env_name})")

    return missing

def _opencode_store_keys() -> dict[str, set[str]] | None:
    """The API keys OpenCode 2 actually uses, per integration, or None when they cannot be read.

    OpenCode 2 imports auth.json once and from then on reads only its own database, so a key
    can match in auth.json and still be stale where OpenCode looks: on 2026-10-18 the store
    held an expired key, auth.json the fresh one, and this check was green. `--standalone`
    reads it without starting the background service; OpenCode 1 has no `auth export`."""
    import json
    import shutil
    import subprocess

    binary = shutil.which("opencode")
    if not binary:
        return None
    try:
        proc = subprocess.run([binary, "auth", "export", "--standalone"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=30, stdin=subprocess.DEVNULL, check=False)
        creds = json.loads(proc.stdout) if proc.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):  # nexgen: allow reason="an unreadable store is not compared: the auth.json check still runs"
        return None
    if not isinstance(creds, list):
        return None
    keys: dict[str, set[str]] = {}
    for cred in creds:
        value = cred.get("value") if isinstance(cred, dict) else None
        if isinstance(value, dict) and value.get("type") == "key" and isinstance(value.get("key"), str):
            keys.setdefault(str(cred.get("integrationID")), set()).add(value["key"])
    return keys


#: secrets.env name -> OpenCode provider whose key must match it.
OPENCODE_PROVIDER_ENV = {
    "DEEPSEEK_API_KEY": "deepseek",
    "NVIDIA_API_KEY": "nvidia",
    "OPENCODE_GO_API_KEY": "opencode-go",
    "OPENCODE_ZEN_API_KEY": "opencode",
}


def _opencode_store_issues(env_vars: dict[str, str]) -> list[str]:
    if not any(env_vars.get(k) for k in OPENCODE_PROVIDER_ENV):
        return []
    store = _opencode_store_keys()
    if store is None:
        return []
    return [f"provider key mismatch for '{provider}' between secrets.env and the OpenCode credential store"
            for env_key, provider in OPENCODE_PROVIDER_ENV.items()
            if env_vars.get(env_key) and env_vars[env_key] not in store.get(provider, set())]


def check_secrets_materialized(home: Path, vault_data: Path | None = None) -> CheckOutcome:
    """Verifies that secrets.env and opencode auth.json are present, have 0600 permissions,
    and their mapped provider credentials are synchronized without drift."""
    secrets_env = home / ".config" / "nexgen" / "secrets.env"
    # The XDG path is canonical: it is the file OpenCode rewrites and the one
    # 'nexgen-secrets materialize' writes, on Linux and Windows alike. On
    # Windows a stale %LOCALAPPDATA% copy can exist (and a Windows Store
    # Python even redirects that path into its own sandbox), so AppData is
    # only a fallback and must never shadow the live XDG file.
    auth_candidates = [home / ".local" / "share" / "opencode" / "auth.json"]
    if os.name == "nt":
        localappdata = os.environ.get("LOCALAPPDATA")
        if localappdata:
            auth_candidates.append(Path(localappdata) / "opencode" / "auth.json")
    opencode_auth = next((c for c in auth_candidates if c.is_file()), auth_candidates[0])

    issues: list[str] = []
    env_vars: dict[str, str] = {}

    if not secrets_env.is_file():
        if vault_data and (vault_data / "99-SECRETS" / "secrets.yaml.age").is_file():
            issues.append("secrets.env is missing (run 'nexgen-secrets materialize')")
    elif os.name != "nt":
        mode = secrets_env.stat().st_mode & 0o777
        if mode & 0o077:
            issues.append(f"secrets.env has loose permissions ({oct(mode)}), expected 0600")

    if secrets_env.is_file():
        try:
            for line in secrets_env.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("export "):
                    line = line[len("export "):].strip()
                if "=" in line:
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip().strip('"').strip("'")
        except (OSError, UnicodeDecodeError):  # nexgen: allow reason="a session file that cannot be read declares nothing, and the next file still counts"
            pass

    _check_opencode_auth(opencode_auth, env_vars, issues)

    issues += _opencode_store_issues(env_vars)

    if issues:
        return CheckOutcome(
            id="security.secrets_materialized",
            severity=Severity.WARN,
            message=t("Secrets or provider credentials drift detected: {issues}", issues="; ".join(issues)),
            action=t("Run 'nexgen-secrets materialize' and verify permissions with 'chmod 600'."),
            detail=", ".join(issues),
        )

    return CheckOutcome(
        id="security.secrets_materialized",
        severity=Severity.OK,
        message=t("Runtime secrets and provider credentials are properly aligned"),
    )






def _check_opencode_auth(opencode_auth: Path, env_vars: dict[str, str], issues: list[str]) -> None:
    import json
    import shutil

    if (shutil.which("opencode") or opencode_auth.exists()) and opencode_auth.is_file():
        if os.name != "nt":
            mode = opencode_auth.stat().st_mode & 0o777
            if mode & 0o077:
                issues.append(f"opencode auth.json has loose permissions ({oct(mode)}), expected 0600")
        try:
            data = json.loads(opencode_auth.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                issues.append("opencode auth.json root is not an object")
            else:
                for env_key, provider in OPENCODE_PROVIDER_ENV.items():
                    if env_vars.get(env_key):
                        auth_entry = data.get(provider)
                        if not isinstance(auth_entry, dict) or auth_entry.get("key") != env_vars[env_key]:
                            issues.append(f"provider key mismatch for '{provider}' between secrets.env and auth.json")
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            issues.append(f"opencode auth.json is not valid JSON ({exc})")


def _normalized(path: Path) -> list[str]:
    """The file's lines without trailing whitespace or trailing blank lines: what differs in meaning, not in editor habits."""
    lines = [line.rstrip() for line in path.read_text(encoding="utf-8").splitlines()]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def check_leak_patterns_twin(vault_data: Path, engine_root: Path) -> CheckOutcome | None:
    """The private Vault keeps a copy of the leak-scan rules the public engine's CI uses.

    Two copies kept in step by a person's memory drifted before: the engine gained provider-token rules
    and the copy the maintainer's own push gate reads did not, so the gate that guards the public repository
    was weaker than the one CI runs. Returns None where there is no Vault copy (every machine but the
    maintainer's), because there is nothing to compare.
    """
    twin = vault_data / "03-INFRA" / "agent-universal-layer" / "sanitize" / "gitleaks.toml"
    source = engine_root / "agent-universal-layer" / "leak-scan" / "gitleaks.toml"
    if not twin.is_file() or not source.is_file():
        return None
    try:
        same = _normalized(twin) == _normalized(source)
    except (OSError, UnicodeDecodeError) as exc:
        return CheckOutcome(id="security.leak_patterns_twin", severity=Severity.UNDETERMINED,
                            message=t("The leak-scan rule copies could not be compared: {error}", error=exc))
    if same:
        return CheckOutcome(id="security.leak_patterns_twin", severity=Severity.OK,
                            message=t("The Vault's leak-scan rules match the engine's"))
    return CheckOutcome(
        id="security.leak_patterns_twin",
        severity=Severity.WARN,
        message=t("The Vault's copy of the leak-scan rules differs from the engine's, so its push gate may be weaker than CI's."),
        action=t("Copy {source} over {twin}, then commit it in the Vault.", source=source, twin=twin),
    )

