"""The administrator's command: add a client, list the clients, revoke one.

One job: edit the clients file (`VAULT_MCP_CLIENTS_FILE`) so that the server only ever holds key fingerprints.
Why it exists: a key must be generated where the administrator can see it once and the server can never
show it again, and the file must stay mode 0600 whoever edits it.

    python -m vault_mcp_server.admin add    --file F --id pc-mario --read comune,direzione --write comune
    python -m vault_mcp_server.admin list   --file F
    python -m vault_mcp_server.admin revoke --file F --id pc-mario

This command is for a person at a keyboard. `add` prints the new key to the terminal, once, and it is
refused when its output is not a terminal. Never ask a model to run it: whatever it prints becomes part of
the conversation, and a key in a conversation is a key that has leaked.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

from .clients import (
    ALL_SPACES,
    CLIENT_ID_RE,
    DEFAULT_CLIENT_ID,
    ClientsFileError,
    check_file_permissions,
    fingerprint,
    parse_clients,
)
from .spaces import SpaceMap, SpacesFileError


def _split(value: str) -> list[str]:
    return sorted({part.strip() for part in value.split(",") if part.strip()})


def _load(path: Path) -> list[dict]:
    """The entries of an existing clients file, checked; an absent file is an empty list."""
    if not path.exists():
        return []
    check_file_permissions(path)
    text = path.read_text(encoding="utf-8")
    parse_clients(text, None)
    return json.loads(text)["clients"]


def _save(path: Path, entries: list[dict]) -> None:
    """Writes the file whole, atomically, readable by its owner only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"clients": entries}, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.chmod(name, 0o600)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def _known_spaces(vault_root: str | None) -> frozenset[str] | None:
    """The spaces of the vault at `vault_root`, or None when the administrator does not say where it is."""
    return SpaceMap.from_vault(Path(vault_root)).names if vault_root else None


def add_client(path: Path, client_id: str, read: list[str], write: list[str], vault_root: str | None = None) -> str:
    """Adds a client and returns its new key; only the key's fingerprint is stored.

    Whatever a client may write it may also read, so `write` is added to `read` here.
    """
    if not CLIENT_ID_RE.match(client_id) or client_id == DEFAULT_CLIENT_ID:
        raise ClientsFileError(f"invalid client id {client_id!r}: lower case letters, digits, '.', '_' or '-'")
    entries = _load(path)
    if any(entry["id"] == client_id for entry in entries):
        raise ClientsFileError(f"client {client_id!r} already exists: revoke it first to issue a new key")
    reach = [ALL_SPACES] if ALL_SPACES in read or ALL_SPACES in write else sorted({*read, *write})
    grant = [ALL_SPACES] if ALL_SPACES in write else write
    key = secrets.token_urlsafe(32)
    entries.append({"id": client_id, "key_sha256": fingerprint(key), "read": reach, "write": grant})
    parse_clients(json.dumps({"clients": entries}), _known_spaces(vault_root))
    _save(path, entries)
    return key


def revoke_client(path: Path, client_id: str) -> None:
    """Removes a client: its key stops working on the server's next request."""
    entries = _load(path)
    kept = [entry for entry in entries if entry["id"] != client_id]
    if len(kept) == len(entries):
        raise ClientsFileError(f"no client {client_id!r} in {path}")
    _save(path, kept)


def list_clients(path: Path) -> list[str]:
    """One line per client: id, read spaces, write spaces. No key, no fingerprint."""
    return [
        f"{entry['id']}\tread={','.join(entry['read'])}\twrite={','.join(entry['write'])}" for entry in _load(path)
    ]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m vault_mcp_server.admin", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("add", "list", "revoke"):
        command = sub.add_parser(name)
        command.add_argument("--file", required=True, help="the clients file (VAULT_MCP_CLIENTS_FILE)")
        if name != "list":
            command.add_argument("--id", required=True, help="the machine's name, e.g. pc-mario")
    add = sub.choices["add"]
    add.add_argument("--read", default="comune", help="comma separated spaces the client may read ('*' = all)")
    add.add_argument("--write", default="", help="comma separated spaces the client may write (also readable)")
    add.add_argument("--vault-root", default=os.getenv("VAULT_ROOT"), help="check the space names against this vault's spaces file")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    path = Path(args.file)
    try:
        if args.command == "add":
            if not sys.stdout.isatty():
                raise ClientsFileError(
                    "refusing to print a key to something that is not a terminal: run this yourself, at a keyboard, never through a model or a script"
                )
            key = add_client(path, args.id, _split(args.read), _split(args.write), args.vault_root)
            print(f"client {args.id} added. Its key, shown only now (store it on that machine, then clear this screen):\n\n{key}\n")
        elif args.command == "revoke":
            revoke_client(path, args.id)
            print(f"client {args.id} revoked")
        else:
            print("\n".join(list_clients(path)))
    except (ClientsFileError, SpacesFileError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
