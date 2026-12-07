"""`nexgen mcp add`: the one-command app install for MCP servers.

Before this, adding a connector meant opening `mcp/manifest.yaml` by hand
and writing YAML with exactly the right indentation, in a file whose
mistakes surface as a failed sync on the next guard cycle — five CLIs
blocked by a two-space slip. The manifest stays the single canonical
source; what changes is who writes the YAML: this command does, atomically,
with a backup and re-validation, so a bad add ends exactly where it started.

The write path is shared with `--adopt` (one implementation of "append
under `servers:` with backup + validation + rollback"), and the same
semantic validation that guards imported stubs guards hand-declared ones:
a server name that means something else in YAML, a URL whose scheme is not
http(s), a command carrying newlines are refused before anything is written.

Secrets never land in the manifest in clear: `--auth-env` takes a variable
NAME, and an `--env` value shaped like a credential is refused with the
`${VAR}` form it must use instead. The renderer expands placeholders from
the environment at render time; the manifest only ever carries references.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from nexgen_core import secret_shapes
from nexgen_core.config import MCP_SERVER_NAME_RE, RUNTIME_TARGETS, RUNTIMES, load_mcp_manifest
from nexgen_core.i18n import t
from nexgen_core.mcp_placement import ABSENT, CLIS, GATEWAY, GATEWAY_KIND, place
from nexgen_core.paths import resolve_home, resolve_vault_data

#: Same shape the renderer accepts as a section name elsewhere; a name that
#: escapes this is exactly the shape that means something else in YAML. It lives
#: in `config`, which the gateway imports: importing this module from there would
#: pull every helper it reaches into the gateway's process.
SERVER_NAME_RE = MCP_SERVER_NAME_RE

#: Values that are credentials wearing plain strings, and names that announce a secret: the
#: definitions live in `nexgen_core.secret_shapes`, shared with every other place that has to
#: refuse, hide or withhold one. The manifest must carry `${VAR}` references, never these.
SECRET_VALUE_RE = secret_shapes.SECRET_VALUE
SENSITIVE_NAME_RE = secret_shapes.SENSITIVE_NAME_SUBSTRING

#: A real environment-variable name, for references the renderer will
#: actually resolve.
ENV_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

#: The gateway as the shipped template declares it. A server routed behind it is unreachable without it, so adding one
#: to a manifest that lacks it (one made from an older template) adds this too.
GATEWAY_ENTRY = {
    "exposure": "eager",
    "tier": "core",
    "transport": "stdio",
    "command": "python3",
    "args": ["${AGENT_ENGINE_ROOT}/agent-universal-layer/mcp/lazy-mcp.py"],
    "env": {"AGENT_VAULT_DATA": "${AGENT_VAULT_DATA}"},
    "targets": list(CLIS),
}


def _manifest_path(vault_data) -> object:
    return vault_data / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"


def parse_targets(raw: str | None) -> list[str]:
    """`--targets codex,claude` or `--targets all`, validated against the
    same RUNTIME_TARGETS the renderer honors. Empty is an error, not a
    synonym for all: an empty shell variable must not silently install a
    server everywhere."""
    if raw is None or raw.strip() == "":
        raise ValueError(t(
            "--targets is required: a comma-separated CLI list or the literal 'all'",
        ))
    if raw.strip().lower() == "all":
        return sorted(RUNTIME_TARGETS)
    targets = [t.strip() for t in raw.split(",") if t.strip()]
    unknown = [t for t in targets if t not in RUNTIME_TARGETS]
    if unknown:
        raise ValueError(t(
            "unknown target(s): {unknown} (known: {known})",
            unknown=", ".join(unknown), known=", ".join(sorted(RUNTIME_TARGETS)),
        ))
    if not targets:
        raise ValueError(t("--targets selected no runtime"))
    return targets


def _parse_env(pairs: list[str] | None) -> dict[str, str]:
    env: dict[str, str] = {}
    for pair in pairs or []:
        key, sep, value = pair.partition("=")
        if not sep or not key.strip():
            raise ValueError(t("--env entries must be KEY=VALUE, got {pair}", pair=pair))
        key = key.strip()
        value = value.strip()
        is_reference = value.startswith("${") and value.endswith("}")
        if is_reference and not ENV_NAME_RE.fullmatch(value[2:-1]):
            raise ValueError(t(
                "{key}=${{...}} must name a real environment variable (letters, digits, underscore)",
                key=key,
            ))
        if not is_reference and (SECRET_VALUE_RE.search(value) or SENSITIVE_NAME_RE.search(key)):
            raise ValueError(t(
                "the entry {key} looks like a credential: pass an environment "
                "reference instead, {key}=${{SOME_VAR}}",
                key=key,
            ))
        env[key] = value
    return env


def _validate_entry_input(
    name: str, command: str | None, url: str | None, auth_env: str | None,
    env: dict[str, str] | None, lazy: bool, readonly: bool,
) -> None:
    """Reject invalid input in the same order as the add command."""
    if not SERVER_NAME_RE.fullmatch(name or ""):
        raise ValueError(t(
            "'{name}' is not a safe manifest key (letters, digits, dot, dash, underscore)",
            name=name,
        ))
    if bool(command) == bool(url):
        raise ValueError(t("give exactly one of --command/--url"))
    if command and not isinstance(command, str):
        raise ValueError(t("--command must be a plain string"))
    if url and not url.startswith(("http://", "https://")):
        raise ValueError(t("--url must be an http(s) URL"))
    if command and auth_env is not None:
        raise ValueError(t(
            "--auth-env only applies to an http server: with --command it would "
            "be silently dropped. Pass credentials through --env instead.",
        ))
    if url and env:
        raise ValueError(t(
            "--env only applies to a stdio server: with --url it would be "
            "silently dropped. Pass headers via --auth-env.",
        ))
    if auth_env is not None and not ENV_NAME_RE.fullmatch(auth_env):
        raise ValueError(t(
            "--auth-env must name a real environment variable (letters, digits, underscore)",
        ))
    if readonly and not lazy:
        raise ValueError(t(
            "--readonly only means something behind the gateway (the default), not with --eager",
        ))


def _build_entry_impl(
    *,
    name: str,
    targets: list[str],
    command: str | None,
    args: list[str] | None,
    url: str | None,
    auth_env: str | None,
    env: dict[str, str] | None,
    lazy: bool,
    readonly: bool,
) -> dict:
    """The manifest entry, validated before anything is written."""
    from nexgen_core.renderer_cli import _validate_stub_entry

    _validate_entry_input(name, command, url, auth_env, env, lazy, readonly)

    entry: dict = {}
    # Mounted by default: an `add` that silently produced an inert entry
    # (the tier gate's default) would be a command that reports success and
    # mounts nothing. Opting OUT of mounting is explicit: --lazy.
    entry["tier"] = "core"
    # Declared outright (the one rule: mcp_placement). The older keys below stay, so an engine that
    # predates `exposure` still places the entry the same way.
    entry["exposure"] = "lazy" if lazy else "eager"
    if url:
        entry["transport"] = "http"
        entry["url"] = url
        if auth_env:
            entry["auth"] = {"env": auth_env}
    else:
        entry["transport"] = "stdio"
        entry["command"] = command
        if args:
            entry["args"] = list(args)
        if env:
            entry["env"] = dict(env)
    if lazy:
        entry["lazy"] = True
        if readonly:
            entry["readonly"] = True
    entry["targets"] = list(targets)

    problem = _validate_stub_entry(name, entry)
    if problem:
        raise ValueError(t("refused: {reason}", reason=problem))
    return entry


def build_entry(
    *,
    name: str,
    targets: list[str],
    command: str | None,
    args: list[str] | None,
    url: str | None,
    auth_env: str | None,
    env: dict[str, str] | None,
    lazy: bool,
    readonly: bool,
) -> dict:
    """The manifest entry, validated before anything is written."""
    return _build_entry_impl(
        name=name, targets=targets, command=command, args=args, url=url,
        auth_env=auth_env, env=env, lazy=lazy, readonly=readonly,
    )


def add_server(
    name: str,
    targets_raw: str | None,
    *,
    command: str | None = None,
    args: list[str] | None = None,
    url: str | None = None,
    auth_env: str | None = None,
    env_pairs: list[str] | None = None,
    lazy: bool = True,
    readonly: bool = False,
    dry_run: bool = False,
    home=None,
    vault_data=None,
) -> tuple[int, str]:
    """Adds one server to the manifest: validated, atomic, roll-backed. Lazy (behind the gateway) unless `lazy=False`.

    Returns (exit code, message). Nothing is rendered here on purpose: the
    manifest is the canonical source, and the next `nexgen sync` (or
    the guard cycle) regenerates the CLIs from it — the same rule that keeps
    hand edits and adopted stubs honest.
    """
    try:
        targets = parse_targets(targets_raw)
        env = _parse_env(env_pairs)
        entry = build_entry(
            name=name, targets=targets, command=command, args=args, url=url,
            auth_env=auth_env, env=env, lazy=lazy, readonly=readonly,
        )
    except ValueError as exc:
        return 2, str(exc)

    return insert_entry(name, entry, dry_run=dry_run, home=home, vault_data=vault_data, targets=targets)


def _insert_entry_impl(
    name: str, entry: dict, *, dry_run: bool = False, home=None, vault_data=None, targets: list[str] | None = None,
) -> tuple[int, str]:
    """Writes an already-validated entry into the manifest: atomic, with a backup, refusing a name that is taken."""
    from nexgen_core.renderer_cli import _emit_manifest_stub, insert_server_stubs

    home_dir = resolve_home(home)
    vault = resolve_vault_data(home_dir, vault_data)
    path = _manifest_path(vault)
    try:
        data = load_mcp_manifest(path)  # type: ignore[arg-type]
    except Exception as exc:  # noqa: BLE001 - render error is reported, never raises
        return 2, t("cannot read the manifest ({error}); fix it before adding", error=exc)
    if name in (data.get("servers") or {}):
        return 2, t("'{name}' is already declared in the manifest: edit it by hand.", name=name)
    if name in (data.get("retired_servers") or []):
        return 2, t(
            "'{name}' is retired: remove it from retired_servers first if you really mean to bring it back.",
            name=name,
        )
    stub = _emit_manifest_stub(name, entry)
    stubs = [stub]
    behind_gateway = any(place(entry, cli).kind == GATEWAY_KIND for cli in CLIS)
    adds_gateway = behind_gateway and GATEWAY not in (data.get("servers") or {}) and name != GATEWAY
    if adds_gateway:
        stubs.insert(0, _emit_manifest_stub(GATEWAY, GATEWAY_ENTRY))
    if dry_run:
        return 0, t("dry run (nothing written). Stub to add under 'servers:':\n{stub}", stub="\n".join(stubs))
    ok, message, _backup = insert_server_stubs(path, stubs)  # type: ignore[arg-type]
    if not ok:
        return 2, message
    shown = targets if targets is not None else entry.get("targets") or []
    done = t(
        "{name} added to the manifest for {targets}. Backup: {backup}.",
        name=name, targets=", ".join(shown), backup=_backup,
    )
    if adds_gateway:
        done += " " + t("The gateway ({gateway}) was not in the manifest, so it was added too: nothing behind it is reachable without it.", gateway=GATEWAY)
    return 0, done


def insert_entry(
    name: str, entry: dict, *, dry_run: bool = False, home=None, vault_data=None, targets: list[str] | None = None,
) -> tuple[int, str]:
    """Writes an already-validated entry into the manifest: atomic, with a backup, refusing a name that is taken."""
    return _insert_entry_impl(
        name, entry, dry_run=dry_run, home=home, vault_data=vault_data, targets=targets,
    )


def _edit_manifest(
    path, home_dir, edit: Callable[[str], tuple[str | None, str]],
) -> tuple[bool, str, object]:
    """Read-modify-write the manifest inside the writer's lock, through the writer's replace path.

    `edit` receives the raw text under the lock and returns (new text, refusal).
    The whole cycle is one lock on purpose: two commands editing different
    servers must not silently drop each other's change.
    """
    from nexgen_core.lock import HostLock
    from nexgen_core.paths import resolve_state_dir
    from nexgen_core.renderer_cli import replace_manifest_text

    lock = HostLock(lock_path=resolve_state_dir(home_dir) / "mcp-manifest.lock", command_name="mcp-manifest-write")
    try:
        lock.acquire()
    except Exception as exc:  # noqa: BLE001 - config error is reported, never raises
        return False, t("could not lock the manifest for writing ({error}).", error=exc), None
    try:
        try:
            raw_text = path.read_text(encoding="utf-8")
        except OSError as exc:
            return False, t("could not read the manifest ({error}).", error=exc), None
        new_text, refusal = edit(raw_text)
        if new_text is None:
            return False, refusal, None
        return replace_manifest_text(path, raw_text, new_text)
    finally:
        lock.release()


def _target_edit_context(name: str, cli: str, enabled: bool, home, vault_data):
    """The manifest, its directory and the new list for one target edit, or why it is refused."""
    if cli not in RUNTIME_TARGETS:
        return 2, t(
            "unknown CLI '{cli}' (known: {known})", cli=cli, known=", ".join(sorted(RUNTIME_TARGETS)),
        ), None
    home_dir = resolve_home(home)
    vault = resolve_vault_data(home_dir, vault_data)
    path = _manifest_path(vault)
    try:
        data = load_mcp_manifest(path)  # type: ignore[arg-type]
    except Exception as exc:  # noqa: BLE001 - render error is reported, never raises
        return 2, t("cannot read the manifest ({error}); fix it first", error=exc), None
    servers = data.get("servers") or {}
    if name not in servers:
        if name in (data.get("retired_servers") or []):
            return 2, t("'{name}' is retired: it is not in the manifest", name=name), None
        return 2, t("no server named '{name}' in the manifest", name=name), None
    entry = servers[name]
    if not isinstance(entry, dict):
        return 2, t("'{name}' is not a server entry; fix the manifest by hand", name=name), None
    raw_targets = entry.get("targets")
    targets = list(RUNTIMES) if raw_targets is None else [str(item) for item in raw_targets]
    updated = [item for item in targets if item != cli]
    before, wake = cli in targets, False
    if enabled:
        updated.append(cli)
        # "On" is what the CLI gets, as `mcp plan` shows it: a listed server can still be mounted nowhere.
        before = before and place(entry, cli).kind != ABSENT
        wake = place({**entry, "targets": updated}, cli).kind == ABSENT
    if wake:
        if place({**entry, "targets": updated, "enabled": True}, cli).kind == ABSENT:
            return 2, t("'{name}' would stay off even when enabled; fix its entry in the manifest by hand", name=name), None
        # Enabling is not per CLI: keep only those that already have it, so no other one gains it.
        updated = [item for item in targets if item != cli and place(entry, item).kind != ABSENT] + [cli]
    return 0, "", {
        "path": path,
        "home_dir": home_dir,
        "before": before,
        "updated": updated,
        "wake": wake,
    }


def _targets_text(raw_text: str, name: str, updated: list[str], wake: bool) -> tuple[str | None, str]:
    """The manifest with the new `targets` (and `enabled: true` when the server needs it), or why not."""
    from nexgen_core.manifest_text import set_entry_flag, set_entry_list

    new_text = set_entry_list(raw_text, name, "targets", updated)
    if new_text is not None and wake:
        new_text = set_entry_flag(new_text, name, "enabled", True)
    if new_text is None:
        return None, t(
            "cannot edit '{name}' safely: its 'targets' field is not a list this command owns; edit it by hand.",
            name=name,
        )
    return new_text, ""


def set_server_target(
    name: str,
    cli: str,
    enabled: bool,
    *,
    dry_run: bool = False,
    home=None,
    vault_data=None,
) -> tuple[int, str, dict | None]:
    """Turns one server on or off for one CLI, in its `targets` list.

    A server that is disabled, or neither core nor enabled, is mounted nowhere:
    turning it on also writes `enabled: true`, for that CLI only.

    No prompt, so a bot can call it: a missing server or CLI is an error with a
    non-zero code, an already-satisfied request writes nothing, and `--dry-run`
    answers with the same payload without touching the file. Nothing is
    rendered here: the CLI sees the change at the next `nexgen sync`.
    """
    code, message, context = _target_edit_context(name, cli, enabled, home, vault_data)
    if context is None:
        return code, message, None
    before, updated = context["before"], context["updated"]
    changed = before != enabled
    payload = {
        "name": name,
        "cli": cli,
        "before": before,
        "after": enabled,
        "changed": changed,
        "needs_sync": changed,
        "dry_run": dry_run,
    }
    state = "on" if enabled else "off"
    if not changed:
        return 0, t("'{name}' is already {state} for {cli}: nothing written.", name=name, state=state, cli=cli), payload
    if dry_run:
        return 0, t(
            "dry run (nothing written): '{name}' would be {state} for {cli} (targets: {targets}).",
            name=name, state=state, cli=cli, targets=", ".join(updated),
        ), payload

    ok, message, backup = _edit_manifest(
        context["path"], context["home_dir"], lambda raw: _targets_text(raw, name, updated, context["wake"]),
    )
    if not ok:
        return 2, message, None
    done = t(
        "'{name}' is now {state} for {cli} (targets: {targets}). Backup: {backup}.",
        name=name, state=state, cli=cli, targets=", ".join(updated) or t("(none)"), backup=backup,
    )
    return 0, done, payload


def remove_server(
    name: str,
    *,
    dry_run: bool = False,
    home=None,
    vault_data=None,
) -> tuple[int, str, dict | None]:
    """Removes one server declaration from the manifest: locked, backed up, validated.

    Only the entry's own bytes leave the file; every other entry and comment
    stays. A bot can call it: an unknown name is an error with a non-zero code,
    and `--dry-run` answers without writing.
    """
    from nexgen_core.manifest_text import delete_entry

    home_dir = resolve_home(home)
    vault = resolve_vault_data(home_dir, vault_data)
    path = _manifest_path(vault)
    try:
        data = load_mcp_manifest(path)  # type: ignore[arg-type]
    except Exception as exc:  # noqa: BLE001 - config error is reported, never raises
        return 2, t("cannot read the manifest ({error}); fix it first", error=exc), None
    if name not in (data.get("servers") or {}):
        if name in (data.get("retired_servers") or []):
            return 2, t("'{name}' is retired: it is not in the manifest", name=name), None
        return 2, t("no server named '{name}' in the manifest", name=name), None
    payload = {"name": name, "removed": True, "changed": True, "needs_sync": True, "dry_run": dry_run}
    if dry_run:
        return 0, t("dry run (nothing written): '{name}' would be removed from the manifest.", name=name), payload

    def edit(raw_text: str):
        new_text = delete_entry(raw_text, name)
        if new_text is None:
            return None, t("cannot find the block of '{name}' in the manifest; remove it by hand.", name=name)
        return new_text, ""

    ok, message, backup = _edit_manifest(path, home_dir, edit)
    if not ok:
        return 2, message, None
    done = t(
        "'{name}' removed from the manifest. Backup: {backup}.",
        name=name, backup=backup,
    )
    return 0, done, payload
