"""The encrypted store: one JSON document, encrypted with `age` for every enrolled machine.

    {"shared":   {NAME: value},                  every machine reads the same value
     "per_host": {HOST: {NAME: base64(age)}},    encrypted again for that machine's key only
     "retired":  [{"name", "sha256", ...}],      dead keys, by fingerprint, never by value
     "recipients": [age public keys]}

The format is the one the Vault's own tool wrote, so a store that already exists opens unchanged.
"""
from __future__ import annotations

import base64
import hashlib
import json

from nexgen_core.files import atomic_write_bytes
from nexgen_core.i18n import t
from nexgen_core.secrets_store import acl, age_cli
from nexgen_core.secrets_store.age_cli import SecretsError
from nexgen_core.secrets_store.layout import Layout

NOENV_SUFFIX = "__NOENV"


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def retired_fingerprints(payload: dict) -> set[str]:
    return {r["sha256"] for r in payload.get("retired", []) if isinstance(r, dict) and r.get("sha256")}


def machine_public_key(layout: Layout) -> str:
    if not layout.public_key.is_file():
        raise SecretsError(t("This machine has no key yet."), t("Run 'nexgen secret set <NAME>': the first one creates it."))
    return layout.public_key.read_text(encoding="utf-8").strip()


def enroll(layout: Layout) -> list[str]:
    """Create this machine's key if it has none, and register it as a recipient; returns ACL warnings."""
    age_cli.require()
    layout.key_dir.mkdir(parents=True, exist_ok=True)
    warnings = acl.restrict(layout.key_dir)
    if not layout.identity.is_file():
        age_cli.keygen(layout.identity)
        layout.identity.chmod(0o600)
    warnings += acl.restrict(layout.identity)
    if not layout.public_key.is_file():
        for line in layout.identity.read_text(encoding="utf-8").splitlines():
            if line.startswith("# public key:"):
                atomic_write_bytes(layout.public_key, (line.split(":", 1)[1].strip() + "\n").encode("utf-8"))
                layout.public_key.chmod(0o600)
                break
    warnings += acl.restrict(layout.public_key)
    _register_recipient(layout)
    return warnings


def _register_recipient(layout: Layout) -> None:
    """Write this machine's recipient file only when its key differs, keeping the line endings it has.

    A rewrite that changed only the line endings left the Vault with a modified file after every `secret set`.
    """
    layout.recipients_dir.mkdir(parents=True, exist_ok=True)
    path = layout.recipients_dir / f"{layout.host}.pub"
    held = path.read_bytes() if path.is_file() else b""
    wanted = machine_public_key(layout).encode("utf-8")
    if held.strip() != wanted:
        atomic_write_bytes(path, wanted + (b"\r\n" if b"\r\n" in held else b"\n"))


def recipients(layout: Layout, payload: dict | None = None) -> list[str]:
    """Every known public key: the registered ones, the ones in the store, and this machine's."""
    found: list[str] = []
    candidates: list[str] = []
    if layout.recipients_dir.is_dir():
        for path in sorted(layout.recipients_dir.glob("*.pub")) + sorted(layout.recipients_dir.glob("*.agepub")):
            try:
                candidates.append(path.read_text(encoding="utf-8").strip())
            except OSError:  # nexgen: allow reason="an unreadable recipient file is skipped; the store is re-encrypted for the others"
                continue
    candidates += list((payload or {}).get("recipients", []))
    if layout.public_key.is_file():
        candidates.append(machine_public_key(layout))
    for key in candidates:
        if key and key.startswith("age1") and key not in found:
            found.append(key)
    return found


def load(layout: Layout) -> dict:
    """The decrypted store, or an empty one when there is none yet."""
    if not layout.store.is_file():
        return {}
    age_cli.require()
    try:
        return json.loads(age_cli.decrypt(layout.store.read_bytes(), layout.identity).decode("utf-8"))
    except (ValueError, OSError, SecretsError) as exc:
        raise SecretsError(
            t("The store could not be read ({error}).", error=type(exc).__name__),
            t("If this machine is new, run 'nexgen secret list' on a machine that already reads the store, "
              "then 'nexgen vault push' there and sync here.")) from exc


def save(layout: Layout, payload: dict) -> None:
    keys = recipients(layout, payload)
    if not keys:
        raise SecretsError(t("No machine is enrolled to read the store."), t("Run 'nexgen secret set <NAME>' on this machine."))
    payload["recipients"] = keys
    data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    atomic_write_bytes(layout.store, age_cli.encrypt(data, keys), preserve_mode=False)
    layout.store.chmod(0o600)


def seal_for_host(value: str, public_key: str) -> str:
    return base64.b64encode(age_cli.encrypt(value.encode("utf-8"), [public_key])).decode("ascii")


def open_host_slot(blob: str, layout: Layout) -> str:
    return age_cli.decrypt(base64.b64decode(blob), layout.identity).decode("utf-8")


def retire(payload: dict, name: str, value: str, reason: str) -> None:
    """Record a dead value by fingerprint only."""
    import datetime

    if fingerprint(value) not in retired_fingerprints(payload):
        payload.setdefault("retired", []).append(
            {"name": name, "sha256": fingerprint(value), "retired_at": datetime.date.today().isoformat(), "reason": reason})


def names(payload: dict, host: str) -> dict[str, list[str]]:
    """The names held, never a value: shared ones, and the ones only this machine reads."""
    return {"shared": sorted(payload.get("shared", {})), "this_host": sorted(payload.get("per_host", {}).get(host, {}))}


