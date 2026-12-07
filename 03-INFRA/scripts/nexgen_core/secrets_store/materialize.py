"""The runtime file: `export NAME='value'` lines, written private, that `deposit_env` reads for the CLIs and servers."""
from __future__ import annotations

import re
import shlex

from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.secrets_store import opencode_auth, store
from nexgen_core.secrets_store.age_cli import SecretsError
from nexgen_core.secrets_store.layout import Layout

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _export(name: str, value: str) -> str:
    if not _NAME.fullmatch(name):
        raise SecretsError(t("'{name}' is not a valid variable name.", name=name))
    if "\x00" in value:
        raise SecretsError(t("The value of '{name}' holds a NUL byte.", name=name))
    return f"export {name}={shlex.quote(value)}"


def lines(payload: dict, layout: Layout) -> list[str]:
    """What this machine exports: the shared keys and its own, minus retired and vault-only (`__NOENV`) ones."""
    retired = store.retired_fingerprints(payload)
    out: list[str] = []
    for name, value in sorted(payload.get("shared", {}).items()):
        if not name.endswith(store.NOENV_SUFFIX) and store.fingerprint(value) not in retired:
            out.append(_export(name, value))
    slots = payload.get("per_host", {}).get(layout.host, {})
    for name in sorted(slots):
        if not name.endswith(store.NOENV_SUFFIX):
            out.append(_export(name, store.open_host_slot(slots[name], layout)))
    return out


def write(payload: dict, layout: Layout) -> int:
    """Write the runtime file (0600, atomic), align OpenCode's credential files, return how many variables it holds."""
    exported = lines(payload, layout)
    atomic_write_text(layout.env_file, "\n".join(exported) + ("\n" if exported else ""), preserve_mode=False)
    layout.env_file.chmod(0o600)
    opencode_auth.write_auth_json(payload)
    opencode_auth.sync_credential_store(payload)
    return len(exported)
