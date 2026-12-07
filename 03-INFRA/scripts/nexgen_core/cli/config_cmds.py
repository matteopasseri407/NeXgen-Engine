"""`nexgen config`: read the Vault's remotes, and change the authoritative one.

The one setting a person may need to change from a phone, so it previews and answers as one object.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

from nexgen_core.cli import machine_out
from nexgen_core.cli.remotes_file import RemotesFileError, read_remotes_file
from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.paths import remotes_config, resolve_vault_data

_REMOTES = "03-INFRA/agent-universal-layer/sync/remotes.yaml"


def cmd_config(args) -> int:
    from nexgen_core.git_ops import resolve_remotes

    vault_data = resolve_vault_data()
    value = getattr(args, "value", None)
    if value is not None:
        if args.field != "authoritative_remote":
            return _refuse(args, 2, t(
                "Only 'authoritative_remote' can be set from the command line; "
                "mirrors are edited in remotes.yaml.",
            ))
        if getattr(args, "json", False) or getattr(args, "dry_run", False):
            return _change(args, vault_data, value.strip())
        return _set_authoritative_remote(vault_data, value)

    auth_remote, mirrors = resolve_remotes(vault_data)
    current = auth_remote if args.field == "authoritative_remote" else list(mirrors)
    if getattr(args, "json", False):
        machine_out.emit({"ok": True, "changed": False, "dry_run": bool(args.dry_run), "field": args.field, "value": current})
        return 0
    print(current if args.field == "authoritative_remote" else "\n".join(current))
    return 0


def _refuse(args, code: int, error: str) -> int:
    if getattr(args, "json", False):
        remedy = t("Run 'nexgen config authoritative_remote <name>' with the name of a Git remote of the Vault.")
        machine_out.emit(machine_out.failure(error, remedy, dry_run=bool(getattr(args, "dry_run", False))))
    else:
        print(error, file=sys.stderr)
    return code


def _change(args, vault_data: Path, remote: str) -> int:
    """The set with a preview or a JSON answer; writing goes through the same function a person's command uses."""
    if not remote:
        return _refuse(args, 2, t("The remote name is empty."))
    try:
        previous = read_remotes_file(remotes_config(vault_data)).get("authoritative_remote")
    except RemotesFileError as exc:
        return _refuse(args, 1, str(exc))
    would_change = previous != remote
    payload = {"ok": True, "changed": False, "dry_run": bool(args.dry_run), "would_change": would_change,
               "field": args.field, "value": remote, "previous": previous}
    if would_change and not args.dry_run:
        code, _out, err = machine_out.run_quietly(lambda: _set_authoritative_remote(vault_data, remote))
        if code:
            return _refuse(args, code, machine_out.first_line(err))
        payload.update(changed=True, next=f"nexgen vault push {_REMOTES}")
    if args.json:
        machine_out.emit(payload)
    else:
        print(t("The authoritative remote would be '{remote}' (now: {previous}). Nothing was written.",
                remote=remote, previous=previous))
    return 0


def _set_authoritative_remote(vault_data: Path, remote: str) -> int:
    """Names the authoritative remote in sync/remotes.yaml, keeping the rest.

    The command exists because the installer's own message says so: a
    single-machine install that named the wrong remote has no other way to
    fix it. The file is the vault's content, so the write is left uncommitted
    on purpose: publishing is a decision made by a separate command.
    """
    path = remotes_config(vault_data)
    try:
        data = read_remotes_file(path)
    except RemotesFileError as exc:
        print(exc, file=sys.stderr)
        return 1
    data["schema_version"] = data.get("schema_version", 1)
    data["authoritative_remote"] = remote.strip()
    data.setdefault("mirrors", [])
    body = (
        "# Written by the installer. `nexgen config authoritative_remote <name>`\n"
        "# changes it; see docs/sync-contract.md for what the two fields mean.\n"
        + yaml.safe_dump(data, sort_keys=False)
    )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(path, body)
    except OSError as exc:
        print(t("Could not write {path}: {error}", path=path, error=exc), file=sys.stderr)
        return 1
    print(t("Authoritative remote set to '{remote}'.", remote=remote.strip()))
    print(t(
        "I saved the new setting but did not publish it. Run: nexgen vault push {file}",
        file=_REMOTES,
    ))
    return 0
