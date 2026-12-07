"""The administrator's command: add a client, list the clients, revoke one.

One job: edit a clients file (`VAULT_MCP_CLIENTS_FILE`) so that the server only ever holds key fingerprints.
Why it exists: a key must be generated where the administrator can see it once and the server can never
show it again, and the file must stay mode 0600 whoever edits it.

    python -m vault_mcp_server.admin add    --file F --id pc-mario --read comune,direzione --write comune
    python -m vault_mcp_server.admin list   --file F
    python -m vault_mcp_server.admin revoke --file F --id pc-mario

On a server with one instance per memory space, name the space and the computer instead of a file
(`computers.py`; the token reads and writes unless `--read-only` or the registry says read only):

    python -m vault_mcp_server.admin add    --space administration --id office-1 [--read-only]
    python -m vault_mcp_server.admin list   --space administration
    python -m vault_mcp_server.admin revoke --space administration --id office-1

Every verb takes `--json` (one object), and the writing ones `--dry-run`, which changes nothing.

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
from .computers import DEFAULT_SPACES_DIR, READ_WRITE, SpaceAccess, grant, load_space, mode_of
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


def add_client(
    path: Path, client_id: str, read: list[str], write: list[str], vault_root: str | None = None,
    *, dry_run: bool = False,
) -> str:
    """Adds a client and returns its new key; only the key's fingerprint is stored.

    Whatever a client may write it may also read, so `write` is added to `read` here. A dry run makes
    every check and stores nothing, and the key it returns opens nothing.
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
    if not dry_run:
        _save(path, entries)
    return key


def revoke_client(path: Path, client_id: str, *, dry_run: bool = False) -> None:
    """Removes a client: its key stops working on the server's next request."""
    entries = _load(path)
    kept = [entry for entry in entries if entry["id"] != client_id]
    if len(kept) == len(entries):
        raise ClientsFileError(f"no client {client_id!r} in {path}")
    if not dry_run:
        _save(path, kept)


def list_clients(path: Path) -> list[str]:
    """One line per client: id, read spaces, write spaces. No key, no fingerprint."""
    return [
        f"{entry['id']}\tread={','.join(entry['read'])}\twrite={','.join(entry['write'])}" for entry in _load(path)
    ]


def computer_modes(path: Path) -> list[dict]:
    """Each computer of a clients file and its mode. Names and modes only."""
    return [{"computer": entry["id"], "mode": mode_of(entry)} for entry in _load(path)]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m vault_mcp_server.admin", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("add", "list", "revoke"):
        command = sub.add_parser(name)
        where = command.add_mutually_exclusive_group(required=True)
        where.add_argument("--file", help="the clients file (VAULT_MCP_CLIENTS_FILE)")
        where.add_argument("--space", help="a space deployed on this server")
        command.add_argument("--spaces-dir", default=str(DEFAULT_SPACES_DIR), help="where the deployed spaces are")
        command.add_argument("--json", action="store_true", help="answer with one JSON object")
        if name != "list":
            command.add_argument("--id", required=True, help="the computer's name, e.g. office-1")
            command.add_argument("--dry-run", action="store_true", help="check and show, change nothing")
    add = sub.choices["add"]
    add.add_argument("--read-only", action="store_true", help="with --space: a token that cannot write")
    add.add_argument("--read", help="with --file: comma separated spaces the client may read ('*' = all)")
    add.add_argument("--write", help="with --file: comma separated spaces the client may write (also readable)")
    add.add_argument("--vault-root", default=os.getenv("VAULT_ROOT"), help="check the space names against this vault's spaces file")
    return parser


def _require_a_keyboard() -> None:
    if not sys.stdout.isatty():
        raise ClientsFileError(
            "refusing to print a key to something that is not a terminal: run this yourself, at a keyboard, never through a model or a script"
        )


def _add(args: argparse.Namespace, path: Path, space: SpaceAccess | None) -> tuple[dict, str]:
    """Issue one token: the answer object and the text a person reads."""
    if space is None:
        if args.read_only:
            raise ClientsFileError("--read-only goes with --space; with --file say what it may --write")
        read, write = _split("comune" if args.read is None else args.read), _split(args.write or "")
        answer = {"computer": args.id}
        where = "on that machine"
    else:
        if args.read is not None or args.write is not None:
            raise ClientsFileError("--read and --write go with --file; a space token is read-write or --read-only")
        mode = space.mode_for(args.id, args.read_only)
        read, write = grant(mode)
        answer = {"computer": args.id, "space": space.space, "mode": mode, "variable": space.token_variable}
        where = f"on that computer as {space.token_variable} ({'read and write' if mode == READ_WRITE else 'read only'})"
    if not args.dry_run:
        _require_a_keyboard()
    key = add_client(path, args.id, read, write, args.vault_root if space is None else None, dry_run=args.dry_run)
    if args.dry_run:
        return answer, f"would add {args.id}: nothing was written"
    text = f"client {args.id} added. Its key, shown only now (store it {where}, then clear this screen):\n\n{key}\n"
    return {**answer, "token": key}, text


def _run(args: argparse.Namespace) -> tuple[dict, str]:
    space = load_space(args.space, Path(args.spaces_dir)) if args.space else None
    if space and args.command != "list":
        args.id = args.id.casefold()  # the registry ignores case, and so does a space's token name
    path = space.clients_file if space else Path(args.file)
    if args.command == "add":
        return _add(args, path, space)
    if args.command == "revoke":
        revoke_client(path, args.id, dry_run=args.dry_run)
        said = f"would revoke {args.id}: nothing was written" if args.dry_run else f"client {args.id} revoked"
        return {"computer": args.id}, said
    computers = computer_modes(path)
    if space is None:
        return {"computers": computers}, "\n".join(list_clients(path))
    return {"computers": computers}, "\n".join(f"{item['computer']}\t{item['mode']}" for item in computers)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    dry_run = getattr(args, "dry_run", False)
    try:
        answer, text = _run(args)
    except (ClientsFileError, SpacesFileError) as exc:
        if args.json:
            print(json.dumps({"ok": False, "changed": False, "error": str(exc),
                              "remedy": "Fix what the error names and run the command again, yourself, at a keyboard."}))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if args.json:
        changed = args.command != "list" and not dry_run
        print(json.dumps({"ok": True, "changed": changed, **({"dry_run": True} if dry_run else {}), **answer}))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
