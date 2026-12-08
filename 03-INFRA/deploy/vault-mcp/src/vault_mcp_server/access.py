"""What the caller of this request may read and write, and who the commit says wrote it.

One job: join the vault's rooms (rooms.py) with the recognised client of the request (clients.py) into
the three questions the service asks: may this client read this path, may it write it, and under which name
does its commit go.
Why it exists: the answer must come from one place, so no tool can forget the filter; `VaultService` asks
here for every path it shows or touches.

Fail-closed rules:
- a deployment governed by a clients file serves no request without an identity: a missing one is a server
  fault and is refused, never treated as full access;
- a rooms file that stops being valid while the server runs refuses every request until it is fixed;
- the rooms file is re-read when its size or modification time changes, so an administrator's `git pull`
  takes effect without a restart.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .clients import LEGACY_CLIENT, Client, current_identity
from .rooms import OLD_ROOMS_RELATIVE_PATH, ROOMS_RELATIVE_PATH, RoomMap, RoomsFileError


class AccessPolicy:
    def __init__(self, vault_root: Path, *, enforcing: bool) -> None:
        self._root = vault_root
        self._rooms_paths = (vault_root / ROOMS_RELATIVE_PATH, vault_root / OLD_ROOMS_RELATIVE_PATH)
        self._enforcing = enforcing
        self._stamp: tuple[tuple[int, int] | None, ...] = ()
        self._map: RoomMap | None = None
        self._error: RoomsFileError | None = None
        self.room_map()  # a malformed file stops the server here, at start

    @staticmethod
    def _file_stamp(path: Path) -> tuple[int, int] | None:
        try:
            stat = path.stat()
        except (FileNotFoundError, NotADirectoryError):  # nexgen: allow reason="no rooms file is a defined state: one room, comune, holding everything"
            return None
        return (stat.st_mtime_ns, stat.st_size)

    def room_map(self) -> RoomMap:
        """The current map of rooms; raises the file's error, every time, while the file is malformed."""
        stamp = tuple(self._file_stamp(path) for path in self._rooms_paths)
        if stamp != self._stamp:
            self._stamp = stamp
            self._error = None
            try:
                self._map = RoomMap.from_vault(self._root)
            except RoomsFileError as exc:  # nexgen: allow reason="kept in self._error and raised on every call below, so a bad file refuses requests"
                # Kept and raised on every call below: a bad file refuses requests, never opens them.
                self._map = None
                self._error = exc
        if self._error is not None:
            raise self._error
        assert self._map is not None
        return self._map

    def client(self) -> Client:
        """The client of this request; full access only where no clients file governs the server."""
        identity = current_identity()
        if identity is not None:
            return identity.client
        if self._enforcing:
            raise PermissionError("no authenticated client for this request: refusing to serve it")
        return LEGACY_CLIENT

    def read_filter(self) -> Callable[[str], bool] | None:
        """The test of what this request may read, or None when it may read everything.

        Taken once per request, so the rooms file is checked once and a bad one refuses even a
        full-access client: nobody is served on a policy that cannot be read.
        """
        rooms = self.room_map()
        client = self.client()
        if client.read is None:
            return None
        return lambda rel_path: client.can_read(rooms.rooms_of(rel_path))

    def can_read(self, rel_path: str) -> bool:
        allowed = self.read_filter()
        return True if allowed is None else allowed(rel_path)

    def can_write(self, rel_path: str) -> bool:
        rooms = self.room_map()
        return self.client().can_write(rooms.rooms_of(rel_path))

    def commit_identity(self, base_name: str) -> tuple[str, str]:
        """The author name and the trailer block of a commit written for the current request.

        The client id is the verified part. The agent label is whatever the caller declared in
        `X-Vault-Agent`, cleaned and cut: a note for the reader of the history, not an identity.
        """
        identity = current_identity()
        client_id = identity.client.id if identity else self.client().id
        trailers = f"Client: {client_id}"
        if identity and identity.agent:
            trailers += f"\nAgent: {identity.agent}"
        return f"{client_id} via {base_name}", trailers
