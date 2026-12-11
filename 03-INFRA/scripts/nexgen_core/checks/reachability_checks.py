"""Reachability checks for 'core'-tier MCP connectors.

Ported from the "MCP connectors — reachability" section of the release's
bash doctor, but made generic: instead of probing hardcoded ports by
connector name, it derives the endpoint to probe directly from the resolved
manifest. Uses only stdlib (socket/urllib) with a short, per-server timeout:
one slow connector must never hold up the whole doctor.

The cloud connector is the other half of the same question: it has no address
on this machine, so what decides whether it is there at all is its key.
"""
from __future__ import annotations

import os
import re
import socket
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlparse

from nexgen_core.checks import key_probe
from nexgen_core.config import RUNTIMES, load_mcp_manifest
from nexgen_core.deposit_env import is_here
from nexgen_core.i18n import t
from nexgen_core.renderer import McpRenderer
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.spaces import node as spaces_node

#: Per-server timeout for the reachability probe (seconds). Deliberately
#: short: the probe is per-connector, not cumulative across the whole
#: manifest, and a slow connector has already held up the entire doctor
#: before.
PROBE_TIMEOUT_SECONDS = 2.5

#: How many servers are probed at the same time. Each probe waits on the
#: network, so asking them one after another spent the *sum* of their timeouts:
#: on a manifest with three unreachable core servers that was 7.5s inside a
#: single check, which is what pushed `doctor --summary` over its budget. Four
#: at a time keeps the check inside a couple of timeouts, still short of the
#: per-server one when the wait is a refusal instead of a timeout.
PROBE_WORKERS = 4

_URL_RE = re.compile(r"https?://[^\s\"']+")


def _is_loopback(host: str) -> bool:
    """Is this address on this machine?"""
    import ipaddress

    if host in ("localhost", "ip6-localhost", "ip6-loopback"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _extract_probe_target(entry: dict) -> str | None:
    """Derive a URL to probe from a resolved MCP connector.

    An http connector declares it directly in `url`. A stdio connector can
    still depend on a local backend reachable over HTTP, declared in `env`
    (e.g. VAULT_OCR_API_URL) or in `args` (a wrapper that connects to a
    local endpoint): we look for it there instead of assuming which
    connector exposes it and how.
    """
    if entry.get("url"):
        return str(entry["url"])

    candidates: list[str] = []
    env = entry.get("env")
    if isinstance(env, dict):
        candidates.extend(str(v) for v in env.values())
    args = entry.get("args")
    if isinstance(args, list):
        candidates.extend(str(a) for a in args)

    for candidate in candidates:
        match = _URL_RE.search(candidate)
        if match:
            return match.group(0)
    return None


def _probe_tcp(url: str, timeout: float) -> tuple[Severity, str]:
    """Probes TCP reachability only: no assumption about the connector's
    application protocol (health path, HTTP verb, expected body).
    """
    parsed = urlparse(url)
    host = parsed.hostname
    if not host:
        return Severity.UNDETERMINED, f"could not determine the host to check in '{url}'"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
        return Severity.OK, f"{host}:{port} responds"
    except ConnectionRefusedError:
        # Refused on loopback means the local service simply is not running,
        # and whether it should be is the user's choice, not the engine's. A
        # fresh install that answered "no services" was getting a red failure
        # for a connector it had just declined — a correct install that looks
        # broken teaches people to ignore the report. Refused by a host
        # somewhere else is different: something declared a server, and the
        # server is not answering.
        if _is_loopback(host):
            return Severity.UNDETERMINED, f"{host}:{port} has nothing listening right now"
        return Severity.BROKEN, f"{host}:{port} refuses the connection (no service listening)"
    except TimeoutError:
        return Severity.UNDETERMINED, f"{host}:{port} did not respond within {timeout}s"
    except OSError as exc:
        return Severity.UNDETERMINED, f"{host}:{port} unreachable ({exc})"


def _probe_many(targets: list[tuple[str, str]], timeout: float) -> dict[str, tuple[Severity, str]]:
    """Ask every server at once, at most `PROBE_WORKERS` of them at a time.

    The answers come back keyed by server name, so the caller keeps the order
    it chose instead of the order the network happened to answer in.
    """
    from concurrent.futures import ThreadPoolExecutor

    if not targets:
        return {}
    with ThreadPoolExecutor(max_workers=min(PROBE_WORKERS, len(targets))) as pool:
        answers = list(pool.map(lambda target: _probe_tcp(target[1], timeout), targets))
    return {name: answer for (name, _url), answer in zip(targets, answers)}


def _bearer_name(entry: dict) -> str:
    """The variable holding the bearer key of an HTTP connector, or "" when there is none to try."""
    auth = entry.get("auth")
    if not entry.get("url") or not isinstance(auth, dict) or auth.get("type") != "bearer":
        return ""
    return str(auth.get("env") or "")


def _key_answers(renderer, entries: dict[str, dict], timeout: float) -> dict[str, tuple[str, int | None]]:
    """Try the key of every reachable connector that has one here, at the same time."""
    from concurrent.futures import ThreadPoolExecutor

    tries = []
    for name, entry in entries.items():
        variable = _bearer_name(entry)
        key = os.environ.get(variable) or renderer.deposit.get(variable) if variable else None
        if key:
            tries.append((name, str(entry["url"]), key))
    if not tries:
        return {}
    with ThreadPoolExecutor(max_workers=min(PROBE_WORKERS, len(tries))) as pool:
        answers = list(pool.map(lambda one: key_probe.ask(one[1], one[2], timeout), tries))
    return {one[0]: answer for one, answer in zip(tries, answers)}


def _key_command(manifest_path: Path, name: str, variable: str) -> str:
    """The command that stores a new key; a space's key belongs to this computer alone."""
    registry = spaces_node.registry_path(manifest_path)
    spaces = spaces_node.reader.load(registry) if registry.is_file() else None
    own = spaces is not None and any(space.connector == name for space in spaces.spaces.values())
    return f"nexgen secret set {variable}" + (" --this-host" if own else "")


def _key_outcome(name: str, status: int | None, answer: str, command: str) -> CheckOutcome:
    """What a connector that is reachable said about the key."""
    id_ = f"mcp.reachable.{name}"
    if answer == key_probe.ACCEPTED:
        return CheckOutcome(id=id_, severity=Severity.OK,
                            message=t("MCP connector '{name}' reachable and the key is accepted", name=name))
    if answer == key_probe.REFUSED:
        return CheckOutcome(
            id=id_, severity=Severity.BROKEN,
            message=t("MCP connector '{name}' is reachable but refuses this computer's key (HTTP {status}).",
                      name=name, status=status),
            action=t("Ask for a new key, then at this computer's keyboard run: {command}", command=command),
        )
    said = f"HTTP {status}" if status else t("no answer")
    return CheckOutcome(
        id=id_, severity=Severity.UNDETERMINED,
        message=t("MCP connector '{name}' is reachable, but the key could not be tried ({detail}).",
                  name=name, detail=said),
        action=t("Check that the service behind '{name}' is running, then rerun the doctor.", name=name),
    )


def _semantic_outcome(name: str, state: str | None, detail: str) -> CheckOutcome | None:
    """What the doctor says about one space's semantic index; None when the server offers no such tool.

    An add-on nobody installed is a warning: the space works, and its owner chose the lexical search only.
    An installed add-on whose index is missing or stale is a fault, because a search that answers nothing
    is worse than a search that is not offered.
    """
    id_ = f"semantic.index.{name}"
    if state == key_probe.SEMANTIC_READY:
        return CheckOutcome(id=id_, severity=Severity.OK,
                            message=t("Semantic index for '{name}' is ready and current.", name=name))
    if state == key_probe.SEMANTIC_NOT_INSTALLED:
        return CheckOutcome(
            id=id_, severity=Severity.WARN,
            message=t("Semantic search is not installed for '{name}'.", name=name),
            action=t("To add it, install the Hybrid RAG add-on on the server and run 'nexgen deploy vault-mcp'."),
        )
    if state == key_probe.SEMANTIC_BROKEN:
        return CheckOutcome(
            id=id_, severity=Severity.BROKEN,
            message=t("Semantic index for '{name}' is missing or stale ({detail}).", name=name, detail=detail),
            action=t("On the server, run 'nexgen deploy vault-mcp' and check the semantic add-on for this space."),
        )
    return None


def _resolved_anywhere(renderer) -> dict[str, dict]:
    """Every server some CLI of this machine is given, resolved once."""
    resolved: dict[str, dict] = {}
    for cli in RUNTIMES:
        try:
            for name, entry in renderer.load_resolved_servers(cli).items():
                resolved.setdefault(name, entry)
        except (OSError, ValueError):
            continue
    return resolved


def check_mcp_reachability(
    vault_data: Path, home: Path, timeout: float = PROBE_TIMEOUT_SECONDS
) -> list[CheckOutcome]:
    """Check that every `tier: core` MCP connector whose precondition is
    met actually responds.

    A connector whose `require_env` is not satisfied is never considered:
    it's not a failure, it's a configuration the user hasn't chosen to
    enable on this machine.
    """
    manifest_path = vault_data / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    if not manifest_path.is_file():
        return []

    renderer = McpRenderer(vault_data=vault_data, home=home)
    resolved = _resolved_anywhere(renderer)

    targets: list[tuple[str, str]] = []
    for name, entry in sorted(resolved.items()):
        if entry.get("tier") != "core":
            continue
        target = _extract_probe_target(entry)
        if target:
            targets.append((name, target))
    answers = _probe_many(targets, timeout)
    keys = _key_answers(renderer, {n: resolved[n] for n, _ in targets if answers[n][0] == Severity.OK}, timeout)

    outcomes: list[CheckOutcome] = []
    for name, _target in targets:
        severity, detail = answers[name]
        id_ = f"mcp.reachable.{name}"
        if name in keys:
            answer, status = keys[name]
            command = _key_command(manifest_path, name, _bearer_name(resolved[name]))
            outcomes.append(_key_outcome(name, status, answer, command))
            if answer == key_probe.ACCEPTED:
                variable = _bearer_name(resolved[name])
                key = os.environ.get(variable) or renderer.deposit.get(variable) if variable else None
                if key:
                    state, detail = key_probe.semantic_index(str(resolved[name]["url"]), str(key), timeout)
                    outcome = _semantic_outcome(name, state, detail)
                    if outcome is not None:
                        outcomes.append(outcome)
        elif severity == Severity.OK:
            outcomes.append(CheckOutcome(
                id=id_, severity=Severity.OK,
                message=t("MCP connector '{name}' reachable", name=name),
            ))
        elif severity == Severity.BROKEN:
            outcomes.append(CheckOutcome(
                id=id_,
                severity=Severity.BROKEN,
                message=t("MCP connector '{name}' is not responding ({detail}).", name=name, detail=detail),
                action=t("Check that the service behind '{name}' is running, then rerun the doctor.", name=name),
            ))
        else:
            outcomes.append(CheckOutcome(
                id=id_,
                severity=Severity.UNDETERMINED,
                message=t("Could not check the reachability of '{name}' ({detail}).", name=name, detail=detail),
                action=t(
                    "Nothing to do if you did not mean to run it. To run the connectors "
                    "on this machine: 'nexgen stack up'."
                ),
            ))
    return outcomes


#: The connector whose gate is a credential the person brings rather than a
#: port the engine configures.
CLOUD_CONNECTOR = "firecrawl"


def check_cloud_connector_key(
    manifest_path: Path, env: Mapping[str, str] | None = None
) -> CheckOutcome:
    """Whether the cloud connector's key is here, never what it is.

    The renderer mounts a server only when its `require_env` variable is set,
    so a machine without the key looked exactly like a machine that never chose
    the connector: nothing anywhere said which. This check says it, and reads
    presence alone — the value is not compared, formatted or logged, so no
    report, alert or CI log can carry it.
    """
    try:
        data = load_mcp_manifest(manifest_path)
    except (OSError, ValueError):
        return CheckOutcome(
            id="mcp.cloud_key",
            severity=Severity.UNDETERMINED,
            message=t("The MCP manifest could not be read, so the {name} key was not checked.",
                      name=CLOUD_CONNECTOR),
        )

    servers = data.get("servers")
    server = servers.get(CLOUD_CONNECTOR) if isinstance(servers, dict) else None
    if not isinstance(server, dict):
        return CheckOutcome(
            id="mcp.cloud_key",
            severity=Severity.OK,
            message=t("The manifest declares no {name} connector: nothing to check", name=CLOUD_CONNECTOR),
        )

    gate = str(server.get("require_env") or "").strip()
    if not gate:
        return CheckOutcome(
            id="mcp.cloud_key",
            severity=Severity.UNDETERMINED,
            message=t("The {name} connector declares no key to check.", name=CLOUD_CONNECTOR),
        )
    if env.get(gate) if env is not None else is_here(gate):
        return CheckOutcome(
            id="mcp.cloud_key",
            severity=Severity.OK,
            message=t("The {name} connector can mount: {gate} is set", name=CLOUD_CONNECTOR, gate=gate),
        )
    return CheckOutcome(
        id="mcp.cloud_key",
        severity=Severity.WARN,
        message=t("The {name} connector is not mounted here: {gate} is not set.",
                  name=CLOUD_CONNECTOR, gate=gate),
        action=t("Store it with 'nexgen secret set {gate}': the value stays in the secret store, "
                 "and the next sync mounts the connector.", gate=gate),
    )
