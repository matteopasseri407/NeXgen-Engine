"""`nexgen mcp exposure`: move a declared server between the gateway and a direct mount.

One job: change where one server lives (`exposure`, plus the older `lazy` flag so an older engine reads the
same), through the manifest writer every other edit uses (locked, validated, backed up). The move never gives
a server to a CLI that did not have it, never switches one on, and is refused when it would break the plan.
"""
from __future__ import annotations

from typing import Any

from nexgen_core.config import RUNTIMES, load_mcp_manifest
from nexgen_core.i18n import t
from nexgen_core.manifest_text import set_entry_flag, set_entry_list, set_entry_word
from nexgen_core.mcp_add import _edit_manifest, _manifest_path
from nexgen_core.mcp_placement import ABSENT, CLIS, DIRECT, EXPOSURES, GATEWAY, GATEWAY_KIND, place, problems
from nexgen_core.paths import resolve_home, resolve_vault_data

#: Servers that must stay mounted: the gateway cannot be behind itself, and the Vault is every session's memory.
ALWAYS_DIRECT = (GATEWAY, "vault-library")


def _read_servers(path, name: str) -> tuple[dict[str, Any] | None, str]:
    """The manifest's servers, or why this name cannot be moved."""
    try:
        data = load_mcp_manifest(path)
    except Exception as exc:  # noqa: BLE001 - config error is reported, never raises
        return None, t("cannot read the manifest ({error}); fix it first", error=exc)
    servers = data.get("servers") or {}
    if not isinstance(servers.get(name), dict):
        if name in (data.get("retired_servers") or []):
            return None, t("'{name}' is retired: it is not in the manifest", name=name)
        return None, t("no server named '{name}' in the manifest", name=name)
    return servers, ""


def _plan_move(servers: dict[str, Any], name: str, exposure: str) -> tuple[dict[str, Any] | None, str]:
    """What the move would do, or why it is refused."""
    if exposure == "lazy" and name in ALWAYS_DIRECT:
        return None, t("'{name}' must stay mounted directly: it cannot go behind the gateway.", name=name)
    entry = servers[name]
    kinds = {cli: place(entry, cli).kind for cli in CLIS}
    mounted = [cli for cli in CLIS if kinds[cli] != ABSENT]
    if not mounted:
        return None, t(
            "'{name}' is off in every CLI: turn it on first with 'nexgen mcp target {name} --cli <cli> on'.", name=name)
    want = DIRECT if exposure == "eager" else GATEWAY_KIND
    listed = list(RUNTIMES) if entry.get("targets") is None else [str(item) for item in entry["targets"]]
    targets = [cli for cli in listed if cli in mounted]
    moved = {**entry, "exposure": exposure, "targets": targets}
    old_problems = problems(servers)
    broken = [line for line in problems({**servers, name: moved}) if line not in old_problems]
    if broken:
        return None, t("'{name}' was not moved, the plan would break: {why}", name=name, why=" ".join(broken))
    before = {kinds[cli] for cli in mounted}
    return {
        "before": "mixed" if len(before) > 1 else ("eager" if before == {DIRECT} else "lazy"),
        "clis": mounted,
        "changed": before != {want},
        "targets": targets if targets != listed else None,
        "had_lazy": "lazy" in entry,
    }, ""


def _edited_text(raw_text: str, name: str, exposure: str, move: dict[str, Any]) -> tuple[str | None, str]:
    """The manifest with the new placement written into that one entry."""
    text = set_entry_word(raw_text, name, "exposure", exposure, EXPOSURES)
    if text is not None and (exposure == "lazy" or move["had_lazy"]):
        text = set_entry_flag(text, name, "lazy", exposure == "lazy")
    if text is not None and move["targets"] is not None:
        text = set_entry_list(text, name, "targets", move["targets"])
    if text is None:
        return None, t("cannot edit '{name}' safely: its entry is not in a shape this command owns; edit it by hand.",
                       name=name)
    return text, ""


def _cost(exposure: str, clis: list[str]) -> str:
    """The sentence a person must read before saying yes."""
    if exposure == "eager":
        return t("Its tools will enter every session of every CLI that has it: {clis}.", clis=", ".join(clis))
    return t("Its tools will be loaded only when asked, through the gateway, in: {clis}.", clis=", ".join(clis))


def set_server_exposure(
    name: str, exposure: str, *, dry_run: bool = False, home=None, vault_data=None,
) -> tuple[int, str, dict | None]:
    """Returns (exit code, message, payload). A refusal has no payload and writes nothing."""
    if exposure not in EXPOSURES:
        return 2, t("exposure must be one of: {known}", known=", ".join(EXPOSURES)), None
    home_dir = resolve_home(home)
    path = _manifest_path(resolve_vault_data(home_dir, vault_data))
    servers, refusal = _read_servers(path, name)
    if servers is None:
        return 2, refusal, None
    move, refusal = _plan_move(servers, name, exposure)
    if move is None:
        return 2, refusal, None
    payload = {
        "name": name, "before": move["before"], "after": exposure, "clis": move["clis"],
        "changed": move["changed"], "needs_sync": move["changed"], "dry_run": dry_run,
    }
    if not move["changed"]:
        return 0, t("'{name}' is already {exposure}: nothing written.", name=name, exposure=exposure), payload
    if dry_run:
        done = t("dry run (nothing written): '{name}' would become {exposure}.", name=name, exposure=exposure)
        return 0, f"{done} {_cost(exposure, move['clis'])}", payload
    ok, message, backup = _edit_manifest(path, home_dir, lambda raw: _edited_text(raw, name, exposure, move))
    if not ok:
        return 2, message, None
    done = t("'{name}' is now {exposure}. Backup: {backup}.", name=name, exposure=exposure, backup=backup)
    return 0, f"{done} {_cost(exposure, move['clis'])}", payload
