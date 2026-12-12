"""What the commands do: set, remove, list. Each returns names and counts, never a value."""
from __future__ import annotations

import re

from nexgen_core.i18n import t
from nexgen_core.secrets_store import materialize, store
from nexgen_core.secrets_store.age_cli import SecretsError
from nexgen_core.secrets_store.layout import Layout

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def check_name(name: str) -> None:
    if not _NAME.fullmatch(name):
        raise SecretsError(t("'{name}' is not a valid key name.", name=name), t("Use letters, digits and underscores, like MY_API_KEY."))


def set_value(layout: Layout, name: str, value: str, *, this_host: bool = False, create_only: bool = False) -> dict:
    """Store one value, rotate it when the name exists, and refresh the runtime file."""
    check_name(name)
    if not value:
        raise SecretsError(t("The value is empty."), t("Type the value, then press Enter."))
    warnings = store.enroll(layout)
    payload = store.load(layout)
    held = payload.setdefault("per_host", {}).setdefault(layout.host, {}) if this_host else payload.setdefault("shared", {})
    if create_only and name in held:
        raise SecretsError(t("'{name}' is already stored.", name=name), t("Run 'nexgen secret set {name}' to replace it.", name=name))
    if store.fingerprint(value) in store.retired_fingerprints(payload):
        raise SecretsError(t("This value for '{name}' was retired as expired or revoked.", name=name),
                           t("Create a new key at the provider and store that one."))
    rotated = False
    if this_host:
        held[name] = store.seal_for_host(value, store.machine_public_key(layout))
    else:
        old = held.get(name)
        rotated = bool(old and old != value)
        if rotated:
            store.retire(payload, name, old, "rotated")
        held[name] = value
    store.save(layout, payload)
    exported = materialize.write(payload, layout)
    return {"name": name, "scope": "this_host" if this_host else "shared", "rotated": rotated,
            "exported": exported, "warnings": warnings}


def remove_value(layout: Layout, name: str, *, revoked: bool = False, host: str | None = None,
                 dry_run: bool = False) -> dict:
    """Drop a shared/current-host name, or one name in a selected host's encrypted slot."""
    check_name(name)
    payload = store.load(layout)
    shared = payload.get("shared", {})
    held = payload.get("per_host", {}).get(host or layout.host, {})
    if (host and name not in held) or (not host and name not in shared and name not in held):
        raise SecretsError(t("'{name}' is not stored.", name=name), t("Run 'nexgen secret list' to see the names."))
    result = {"name": name, "revoked": revoked, **({"host": host} if host else {})}
    if dry_run:
        return result
    if revoked and name in shared:
        store.retire(payload, name, shared[name], "revoked")
    if not host:
        shared.pop(name, None)
    held.pop(name, None)
    store.save(layout, payload)
    return {**result, "exported": materialize.write(payload, layout)}


def rename_value(layout: Layout, old: str, new: str, *, dry_run: bool = False) -> dict:
    """Give a stored key another name, wherever it is held (shared, this machine, other machines).

    Only the name moves: a machine's own value stays sealed for that machine, and retired values are kept by
    fingerprint, so a rename can neither expose nor revive anything.
    """
    check_name(old)
    check_name(new)
    payload = store.load(layout)
    slots = {"shared": payload.get("shared", {})}
    for host, held in payload.get("per_host", {}).items():
        slots["this_host" if host == layout.host else f"host:{host}"] = held
    moved = [scope for scope, held in slots.items() if old in held]
    if not moved:
        raise SecretsError(t("'{name}' is not stored.", name=old), t("Run 'nexgen secret list' to see the names."))
    if any(new in held for held in slots.values()):
        raise SecretsError(t("'{name}' is already stored.", name=new), t("Pick a name that is not stored, or remove that one first."))
    result = {"old": old, "new": new, "moved": [m.split(":")[0] for m in moved]}
    if dry_run:
        return result
    for scope in moved:
        slots[scope][new] = slots[scope].pop(old)
    store.save(layout, payload)
    return {**result, "exported": materialize.write(payload, layout)}


def list_names(layout: Layout) -> dict:
    """The names held, by scope, and how many machines can read the store."""
    payload = store.load(layout)
    if payload and set(store.recipients(layout, payload)) != set(payload.get("recipients", [])):
        store.save(layout, payload)  # a machine enrolled since the last write: re-encrypt so it can read the store
        materialize.write(payload, layout)
    return {**store.names(payload, layout.host), "machines": len(payload.get("recipients", []))}
