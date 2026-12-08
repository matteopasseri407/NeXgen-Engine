"""Which room a note belongs to: the one fact every access decision starts from.

One job: read `03-INFRA/agent-universal-layer/rooms.yaml` and answer "which rooms claim this path".
Why it exists: a company vault needs rooms (a management folder only two machines may see), and the room
rules must live in the versioned vault, changed by an administrator from git, never through this server.
A room is a folder rule inside one server; a memory space (`nexgen_core.spaces`) is a server of its own.
Until this release rooms were called spaces: `spaces.yaml` in the same folder, and a `spaces:` first line,
are still read. Both files at once are refused, so no rule is dropped without anyone seeing it.

Rules the rest of the server relies on:
- a note is claimed by every room whose patterns match the path or one of its parent folders; a note nobody
  claims belongs to the implicit room `comune`; a client may touch a note only when it holds ALL the rooms
  that claim it (the conservative reading of an overlap);
- matching is case-insensitive, so `02-Direzione/` cannot dodge a rule written for `02-DIREZIONE/**`;
- a path that cannot be classified (`..`, absolute, NUL) belongs to a room nobody holds, so it is denied;
- no file means one room, `comune`, holding everything: the server behaves as it did before rooms existed;
- a malformed file is an error, never a silently open vault.

The container ships without PyYAML, so the file is read by a small strict reader of the one shape it uses
(the tests hold it to PyYAML's reading of the same text). Anything it does not understand is refused.
"""
from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from pathlib import Path

COMMON_ROOM = "comune"
ROOMS_RELATIVE_PATH = "03-INFRA/agent-universal-layer/rooms.yaml"
#: The old name of the file, read for this release only.
OLD_ROOMS_RELATIVE_PATH = "03-INFRA/agent-universal-layer/spaces.yaml"
#: Held by nobody: what an unclassifiable path belongs to.
UNCLAIMABLE = "\0unclaimable"

ROOM_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_KEY_LINE_RE = re.compile(r"^(?P<indent>\s*)(?P<dash>-\s+)?(?P<key>[A-Za-z_]+):(?:\s+(?P<value>.*))?$")
_ITEM_LINE_RE = re.compile(r"^(?P<indent>\s*)-\s+(?P<value>.+)$")
_UNQUOTED_FORBIDDEN_START = set("*&!|>%@`{}[]?:,#'\"")


class RoomsFileError(ValueError):
    """The rooms file exists but cannot be trusted: the server must not start, or serve, on it."""


@dataclass(frozen=True, slots=True)
class Room:
    name: str
    patterns: tuple[re.Pattern[str], ...]


def _strip_comment(line: str) -> str:
    """The line without a trailing `# comment` (a `#` inside quotes stays)."""
    quote = ""
    for index, char in enumerate(line):
        if quote:
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "#" and (index == 0 or line[index - 1] in " \t"):
            return line[:index].rstrip()
    return line.rstrip()


def _scalar(raw: str, where: str) -> str:
    """One scalar as YAML would read it, refusing the forms this reader does not model."""
    text = raw.strip()
    if not text:
        raise RoomsFileError(f"{where}: empty value")
    if text[0] in "'\"":
        if len(text) < 2 or text[-1] != text[0]:
            raise RoomsFileError(f"{where}: unbalanced quote in {text!r}")
        return text[1:-1]
    if text[0] in _UNQUOTED_FORBIDDEN_START:
        raise RoomsFileError(f"{where}: quote values that start with {text[0]!r}: {text!r}")
    if ": " in text or text.endswith(":"):
        raise RoomsFileError(f"{where}: quote values that contain a colon: {text!r}")
    return text


def _inline_list(raw: str, where: str) -> list[str]:
    inner = raw.strip()[1:-1].strip()
    return [_scalar(part, where) for part in inner.split(",")] if inner else []


def _parse_rooms_text(text: str, source: str) -> list[tuple[str, list[str]]]:
    """The `(name, paths)` pairs of the file: a strict reader of `rooms: [{name, paths}]`."""
    entries: list[tuple[str, list[str]]] = []
    root_key = ""
    in_paths = False
    for number, original in enumerate(text.splitlines(), start=1):
        line = _strip_comment(original)
        if not line.strip():
            continue
        where = f"{source}:{number}"
        if "\t" in line[: len(line) - len(line.lstrip())]:
            raise RoomsFileError(f"{where}: tabs are not allowed as indentation")
        if not root_key:
            root = _KEY_LINE_RE.match(line)
            if not root or root["indent"] or root["dash"] or root["key"] not in ("rooms", "spaces"):
                raise RoomsFileError(f"{where}: the file must start with 'rooms:'")
            value = (root["value"] or "").strip()
            if value and value != "[]":
                raise RoomsFileError(f"{where}: '{root['key']}:' takes a list of entries (or []), not {value!r}")
            root_key = root["key"]
            continue
        item = _KEY_LINE_RE.match(line)
        if item and item["dash"] and item["key"] == "name":
            entries.append((_scalar(item["value"] or "", where), []))
            in_paths = False
        elif item and not item["dash"] and item["indent"] and item["key"] == "paths" and entries:
            value = (item["value"] or "").strip()
            if value.startswith("[") and value.endswith("]"):
                entries[-1][1].extend(_inline_list(value, where))
                in_paths = False
            elif value:
                raise RoomsFileError(f"{where}: 'paths:' takes a list, not {value!r}")
            else:
                in_paths = True
        elif in_paths and (path_item := _ITEM_LINE_RE.match(line)):
            entries[-1][1].append(_scalar(path_item["value"], where))
        else:
            raise RoomsFileError(f"{where}: cannot read {original.strip()!r}; the file holds only 'name' and 'paths' per room")
    if not root_key:
        raise RoomsFileError(f"{source}: empty file; write 'rooms: []' for no named room")
    return entries


def _normalize_path(value: str) -> str | None:
    """The comparison form of a path (lower case, `/`, no `./`), or None when it cannot be classified."""
    if "\0" in value:
        return None
    cleaned = value.replace("\\", "/").strip().lower()
    if cleaned.startswith("/") or re.match(r"^[a-z]:/", cleaned):
        return None
    normalized = posixpath.normpath(cleaned)
    if normalized in {"", "."} or normalized == ".." or normalized.startswith("../"):
        return None
    return normalized


def _glob_regex(pattern: str, where: str) -> re.Pattern[str]:
    """A folder glob as a regex over the lower-cased path: `*` stays in one segment, `**` crosses folders."""
    normalized = _normalize_path(pattern.rstrip("/") or pattern)
    if normalized is None or any(part == ".." for part in pattern.replace("\\", "/").split("/")):
        raise RoomsFileError(f"{where}: path pattern {pattern!r} must be relative to the vault and free of '..'")
    out: list[str] = []
    index = 0
    while index < len(normalized):
        if normalized.startswith("**/", index):
            out.append("(?:.*/)?")
            index += 3
        elif normalized.startswith("**", index):
            out.append(".*")
            index += 2
        elif normalized[index] == "*":
            out.append("[^/]*")
            index += 1
        elif normalized[index] == "?":
            out.append("[^/]")
            index += 1
        else:
            out.append(re.escape(normalized[index]))
            index += 1
    return re.compile("".join(out))


class RoomMap:
    """The rooms of one vault, and which of them claim a given path."""

    def __init__(self, rooms: tuple[Room, ...] = ()) -> None:
        self._rooms = rooms
        self.names = frozenset({COMMON_ROOM, *(room.name for room in rooms)})

    @classmethod
    def from_text(cls, text: str, source: str = ROOMS_RELATIVE_PATH) -> RoomMap:
        rooms: list[Room] = []
        seen: set[str] = set()
        for name, paths in _parse_rooms_text(text, source):
            where = f"{source} (room {name!r})"
            if not ROOM_NAME_RE.match(name):
                raise RoomsFileError(f"{where}: a room name is lower case letters, digits, '-' and '_'")
            if name == COMMON_ROOM:
                raise RoomsFileError(f"{where}: '{COMMON_ROOM}' is implicit (everything no room claims): do not declare it")
            if name in seen:
                raise RoomsFileError(f"{where}: declared twice")
            if not paths:
                raise RoomsFileError(f"{where}: a room needs at least one path pattern")
            seen.add(name)
            rooms.append(Room(name, tuple(_glob_regex(path, where) for path in paths)))
        return cls(tuple(rooms))

    @classmethod
    def from_vault(cls, vault_root: Path) -> RoomMap:
        """The map of the vault's rooms file; one room with everything when there is none."""
        found = [name for name in (ROOMS_RELATIVE_PATH, OLD_ROOMS_RELATIVE_PATH) if (vault_root / name).is_file()]
        if not found:
            return cls()
        if len(found) > 1:
            raise RoomsFileError(
                f"{ROOMS_RELATIVE_PATH} and {OLD_ROOMS_RELATIVE_PATH} both exist: keep every rule in rooms.yaml "
                "and delete spaces.yaml"
            )
        source, path = found[0], vault_root / found[0]
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise RoomsFileError(f"{source}: cannot be read: {exc}") from exc
        return cls.from_text(text, source)

    def rooms_of(self, rel_path: str) -> frozenset[str]:
        """Every room that claims the path, or `comune` alone when none does."""
        normalized = _normalize_path(rel_path)
        if normalized is None:
            return frozenset({UNCLAIMABLE})
        parts = normalized.split("/")
        prefixes = ["/".join(parts[:count]) for count in range(1, len(parts) + 1)]
        claimed = {
            room.name
            for room in self._rooms
            if any(pattern.fullmatch(prefix) for pattern in room.patterns for prefix in prefixes)
        }
        return frozenset(claimed) or frozenset({COMMON_ROOM})
