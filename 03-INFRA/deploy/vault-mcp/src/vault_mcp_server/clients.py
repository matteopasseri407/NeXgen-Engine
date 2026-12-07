"""Who is calling: one key per machine, and what each machine may read and write.

One job: load the clients file, recognise a presented key, and carry the recognised client through a request.
Why it exists: one shared token cannot say which machine wrote a note, nor keep a machine out of a space.

The clients file lives on the server OUTSIDE the vault repository (`VAULT_MCP_CLIENTS_FILE`), is JSON, and
must be readable by its owner only (0600) wherever the platform has such permissions. It never holds a key,
only the SHA-256 fingerprint of one (`vault_mcp_server.admin` mints keys and writes the file):

    {"clients": [{"id": "pc-mario", "key_sha256": "<64 hex>", "read": ["comune"], "write": ["comune"]}]}

`read` and `write` name spaces; `"*"` means every space. Everything a client writes it can also read
(`write` must be inside `read`), because a note a client may not read answers as if it did not exist.
Revoking a client is deleting its entry: the file is re-read when it changes, no restart needed.
A space instance (computers.py) uses the same file with `"*"` or `[]`: read-write, or read only.

The identity travels in a context variable set by the HTTP middleware. The agent label a caller may declare in
`X-Vault-Agent` is a label, not an identity: the client id is the only verified name.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from hmac import compare_digest
from pathlib import Path

ALL_SPACES = "*"
DEFAULT_CLIENT_ID = "default"
#: The client of the deploy's own check: it may read, never write.
PROBE_CLIENT_ID = "deploy-probe"
CLIENT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
FINGERPRINT_RE = re.compile(r"^[0-9a-f]{64}$")
AGENT_LABEL_MAX = 64
_AGENT_CHARS_RE = re.compile(r"[^A-Za-z0-9._ -]")


class ClientsFileError(ValueError):
    """The clients file cannot be trusted: the server must not start, or authenticate, on it."""


def fingerprint(key: str) -> str:
    """The SHA-256 hex digest of a key: all the server ever stores of it."""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def sanitize_agent_label(raw: str | None) -> str | None:
    """The declared bot name reduced to `A-Za-z0-9._ -`, collapsed and cut; None when nothing is left.

    The label is declared by the caller and nothing here verifies it: it is a note for the reader of the
    history, never a reason to grant anything.
    """
    if not raw:
        return None
    label = " ".join(_AGENT_CHARS_RE.sub("", " ".join(raw.split())).split())[:AGENT_LABEL_MAX].strip()
    return label or None


@dataclass(frozen=True, slots=True)
class Client:
    """A recognised caller. `read`/`write` of None mean every space."""

    id: str
    read: frozenset[str] | None
    write: frozenset[str] | None

    def can_read(self, spaces: frozenset[str]) -> bool:
        return self.read is None or spaces <= self.read

    def can_write(self, spaces: frozenset[str]) -> bool:
        return self.write is None or spaces <= self.write


#: The client of a deployment with no clients file: the one shared token, full access, as before.
LEGACY_CLIENT = Client(DEFAULT_CLIENT_ID, None, None)


@dataclass(frozen=True, slots=True)
class Identity:
    client: Client
    agent: str | None = None


_IDENTITY: ContextVar[Identity | None] = ContextVar("vault_mcp_identity", default=None)


def current_identity() -> Identity | None:
    """The identity of the request being served, or None outside one."""
    return _IDENTITY.get()


@contextmanager
def serving(identity: Identity):
    """Run a block as `identity` (the middleware wraps each request in this)."""
    token = _IDENTITY.set(identity)
    try:
        yield
    finally:
        _IDENTITY.reset(token)


@contextmanager
def declaring(label: str | None):
    """Run one call under the bot name the caller declared for it; the computer stays the token's.

    Outside a request there is no identity to add it to, and nothing is invented.
    """
    identity, agent = current_identity(), sanitize_agent_label(label)
    if identity is None or agent is None:
        yield
        return
    with serving(Identity(identity.client, agent)):
        yield


def _space_list(value: object, field: str, where: str, known: frozenset[str] | None) -> frozenset[str] | None:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ClientsFileError(f"{where}: '{field}' must be a list of space names")
    names = frozenset(value)
    if ALL_SPACES in names:
        if names != {ALL_SPACES}:
            raise ClientsFileError(f"{where}: '{ALL_SPACES}' in '{field}' must stand alone")
        return None
    unknown = sorted(names - known) if known is not None else []
    if unknown:
        raise ClientsFileError(
            f"{where}: '{field}' names spaces the vault does not define: {', '.join(unknown)} "
            f"(defined: {', '.join(sorted(known))})"
        )
    return names


def _parse_client(entry: object, index: int, known: frozenset[str] | None) -> tuple[Client, str]:
    where = f"clients[{index}]"
    if not isinstance(entry, dict):
        raise ClientsFileError(f"{where}: must be an object")
    client_id = entry.get("id")
    if not isinstance(client_id, str) or not CLIENT_ID_RE.match(client_id):
        raise ClientsFileError(f"{where}: 'id' must be lower case letters, digits, '.', '_' or '-' (max 64)")
    where = f"client {client_id!r}"
    if client_id == DEFAULT_CLIENT_ID:
        raise ClientsFileError(f"{where}: '{DEFAULT_CLIENT_ID}' is reserved for the legacy shared token")
    digest = entry.get("key_sha256")
    if not isinstance(digest, str) or not FINGERPRINT_RE.match(digest):
        raise ClientsFileError(f"{where}: 'key_sha256' must be 64 lower case hex characters")
    read = _space_list(entry.get("read"), "read", where, known)
    write = _space_list(entry.get("write"), "write", where, known)
    if read is not None and (write is None or not write <= read):
        raise ClientsFileError(f"{where}: every space in 'write' must also be in 'read'")
    return Client(client_id, read, write), digest


def parse_clients(text: str, known_spaces: frozenset[str] | None) -> tuple[tuple[Client, str], ...]:
    """The `(client, fingerprint)` pairs of a clients file's text; any defect is an error.

    `known_spaces` of None skips the check of space names (the admin command, run where the vault is not).
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ClientsFileError(f"not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("clients"), list):
        raise ClientsFileError("must be an object with a 'clients' list")
    pairs = tuple(_parse_client(entry, number, known_spaces) for number, entry in enumerate(data["clients"]))
    ids = [client.id for client, _ in pairs]
    prints = [digest for _, digest in pairs]
    if len(set(ids)) != len(ids):
        raise ClientsFileError("a client id appears twice")
    if len(set(prints)) != len(prints):
        raise ClientsFileError("two clients share one key")
    return pairs


def check_file_permissions(path: Path) -> None:
    """Refuses a clients file other users can read or write, where the platform has such permissions."""
    if os.name == "nt":
        return
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        raise ClientsFileError(f"{path} is mode {mode:04o}: it must be readable by its owner only (chmod 600)")


class ClientRegistry:
    """The clients of a deployment, re-read whenever the file changes, and the check of a presented key.

    `known_spaces` is asked at each (re)load, so a space an administrator adds to the spaces file can be
    granted to a client without restarting the server.
    """

    def __init__(
        self,
        path: Path | None,
        *,
        known_spaces: Callable[[], frozenset[str]],
        legacy_token: str | None = None,
        allow_legacy_token: bool = False,
        probe_token: str | None = None,
    ) -> None:
        self._path = path
        self._probe = probe_token if path is not None else None
        self._known_spaces = known_spaces
        self._legacy = legacy_token if (path is None or allow_legacy_token) and legacy_token else None
        self._pairs: tuple[tuple[Client, bytes], ...] = ()
        self._stamp: tuple[int, int] | None = None
        if path is not None:
            self._reload()
            if not self._pairs and self._legacy is None and self._probe is None:
                raise ClientsFileError(f"{path} holds no client and the legacy token is not allowed: nobody could authenticate")

    @property
    def enforcing(self) -> bool:
        """True when a clients file governs access (so an unidentified request must be refused)."""
        return self._path is not None

    def _reload(self) -> None:
        assert self._path is not None
        try:
            stat = self._path.stat()
            check_file_permissions(self._path)
            text = self._path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ClientsFileError(f"{self._path}: cannot be read: {exc}") from exc
        try:
            pairs = parse_clients(text, self._known_spaces())
        except ClientsFileError as exc:
            raise ClientsFileError(f"{self._path}: {exc}") from exc
        self._pairs = tuple((client, digest.encode("ascii")) for client, digest in pairs)
        self._stamp = (stat.st_mtime_ns, stat.st_size)

    def _refresh(self) -> None:
        if self._path is None:
            return
        try:
            stat = self._path.stat()
        except OSError as exc:
            self._stamp = None
            raise ClientsFileError(f"{self._path}: cannot be read: {exc}") from exc
        if self._stamp != (stat.st_mtime_ns, stat.st_size):
            self._reload()

    def authenticate(self, key: str) -> Client | None:
        """The client owning `key`, or None. Every entry is compared, so timing does not say which one was close."""
        self._refresh()
        if not key:
            return None
        presented = fingerprint(key).encode("ascii")
        found: Client | None = None
        for client, stored in self._pairs:
            if compare_digest(presented, stored):
                found = client
        if found is None and self._legacy is not None and compare_digest(key.encode("utf-8"), self._legacy.encode("utf-8")):
            found = LEGACY_CLIENT
        if found is None and self._probe is not None and compare_digest(key.encode("utf-8"), self._probe.encode("utf-8")):
            found = Client(PROBE_CLIENT_ID, None, frozenset())
        return found
