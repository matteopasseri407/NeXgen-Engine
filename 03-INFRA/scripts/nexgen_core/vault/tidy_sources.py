"""Which parts of this computer's memory a tidy pass reads, and what changed since the last one.

One job: turn the Vault notes and the Orca bots' memory into two numbered lists
(rows to promote, notes to tidy) with every sensitive folder, prefix and tag
already left out, plus the snapshot the next run compares against. No model and
no writes here: one scan, one decision list, one local state.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nexgen_core.tools.vault_map import scan as map_scan
from nexgen_core.vault.tidy_config import TidyConfig

MEMORY_FILE = "MEMORY.md"
SKIP_DIRS = {".git", ".obsidian", "node_modules", "__pycache__", ".venv", "venv"}
FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
TAG_LINE_RE = re.compile(r"^\s*tags:\s*(.*)$", re.MULTILINE)
LIST_ITEM_RE = re.compile(r"^\s*-\s+(.+?)\s*$")
HEADING_RE = re.compile(r"^\s*#\s+(.+?)\s*$", re.MULTILINE)
BULLET_RE = re.compile(r"^\s*-\s+(.*\S)\s*$")
EXCERPT_CHARS = 700


@dataclass
class MemoryItem:
    """One row of a bot's memory: a bullet of MEMORY.md, or a whole memory note."""

    ref: str = ""
    key: str = ""
    bot: str = ""
    path: Path | None = None
    line: int = 0
    text: str = ""
    body: str = ""
    digest: str = ""
    kind: str = "row"


@dataclass
class NoteItem:
    """One Vault note, with its full text kept in memory for the operation that reads it."""

    ref: str = ""
    rel: str = ""
    path: Path | None = None
    title: str = ""
    text: str = ""
    digest: str = ""
    mtime: float = 0.0


@dataclass
class TidyState:
    """The snapshot the next run compares against: content hashes, never content."""

    last_run: str | None = None
    notes: dict[str, str] = field(default_factory=dict)
    rows: dict[str, list[str]] = field(default_factory=dict)
    memory_files: dict[str, str] = field(default_factory=dict)


@dataclass
class Collected:
    """What this pass will show the model, and the snapshot that follows a successful pass."""

    rows: list[MemoryItem] = field(default_factory=list)
    notes: list[NoteItem] = field(default_factory=list)
    broken: list[dict[str, str]] = field(default_factory=list)
    all_row_count: int = 0
    note_snapshot: dict[str, str] = field(default_factory=dict)
    row_snapshot: dict[str, list[str]] = field(default_factory=dict)
    memory_snapshot: dict[str, str] = field(default_factory=dict)

    @property
    def has_work(self) -> bool:
        """True when at least one row or note is new or changed."""
        return bool(self.rows or self.notes)


def digest(text: str) -> str:
    """sha256 of the text after CRLF normalization, the same rule vault-groom uses."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8", errors="replace")).hexdigest()


def frontmatter_tags(text: str) -> set[str]:
    """The tags declared in a note's YAML frontmatter, lowercased and without the `#`."""
    match = FRONTMATTER_RE.match(text)
    if not match:
        return set()
    lines = match.group(1).splitlines()
    tags: set[str] = set()
    for index, line in enumerate(lines):
        found = TAG_LINE_RE.match(line)
        if not found:
            continue
        rest = found.group(1).strip()
        if rest.startswith("["):
            parts = rest.strip("[]").split(",")
        elif rest:
            parts = rest.split(",")
        else:
            parts = [item.group(1) for item in (LIST_ITEM_RE.match(follow) for follow in lines[index + 1:]) if item]
        tags.update(part.strip().strip("'\"").lower().lstrip("#") for part in parts if part.strip())
    return {tag for tag in tags if tag}


def note_title(text: str, path: Path) -> str:
    """The first level-one heading, or the file name."""
    body = FRONTMATTER_RE.sub("", text, count=1)
    heading = HEADING_RE.search(body)
    return heading.group(1).strip() if heading else path.stem


def _excluded(rel: str, text: str, config: TidyConfig) -> bool:
    """A note is out when its path or its frontmatter tags name a sensitive subject."""
    folded = [part.lower() for part in Path(rel).parts]
    if any(folder in folded for folder in config.exclude_folders):
        return True
    if config.archive_root and (rel == config.archive_root or rel.startswith(config.archive_root + "/")):
        return True
    lowered = rel.lower()
    if any(lowered.startswith(prefix) for prefix in config.exclude_prefixes):
        return True
    return bool(frontmatter_tags(text) & set(config.exclude_tags))


def _row_tagged(text: str, tags: tuple[str, ...]) -> bool:
    """A memory row that carries one of the excluded tags as `#tag`."""
    lowered = text.lower()
    return any(re.search(rf"#{re.escape(tag)}\b", lowered) for tag in tags)


def _vault_notes(vault: Path, config: TidyConfig) -> list[NoteItem]:
    """Every readable note outside the excluded paths, newest first."""
    found: list[NoteItem] = []
    for path in sorted(vault.rglob("*.md")):
        if not path.is_file() or any(part in SKIP_DIRS or part.startswith(".") for part in path.parts):
            continue
        rel = path.relative_to(vault).as_posix()
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:  # nexgen: allow reason="an unreadable note is left out, never guessed at"
            continue
        if _excluded(rel, text, config):
            continue
        found.append(NoteItem(
            rel=rel, path=path, title=note_title(text, path), text=text,
            digest=digest(text), mtime=path.stat().st_mtime,
        ))
    return sorted(found, key=lambda note: (-note.mtime, note.rel))


def _bot_dirs(home: Path, config: TidyConfig) -> list[Path]:
    """The bots of this computer, minus the ones the config keeps out."""
    root = Path(config.bots_root).expanduser() if config.bots_root else home / ".orca" / "bots"
    if not root.is_absolute():
        root = home / root
    if not root.is_dir():
        return []
    return [
        path for path in sorted(root.iterdir())
        if path.is_dir() and path.name.lower() not in config.exclude_bots
        and (path / "bot.json").is_file() and (path / "SOUL.md").is_file()
    ]


def _memory_files(bot_dir: Path) -> list[tuple[str, Path]]:
    """A bot's durable-memory files: MEMORY.md first, then the topic notes under memory/."""
    files: list[tuple[str, Path]] = []
    memory = bot_dir / MEMORY_FILE
    if memory.is_file():
        files.append(("row", memory))
    topics = bot_dir / "memory"
    if topics.is_dir():
        for path in sorted(topics.rglob("*.md")):
            rel = path.relative_to(bot_dir).as_posix()
            if "journal/" in rel or path.name.lower().startswith("archive"):
                continue
            files.append(("note", path))
    return files


def _rows(path: Path) -> list[tuple[int, str]]:
    """The bullet rows of MEMORY.md, with their 1-based line number."""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:  # nexgen: allow reason="an unreadable MEMORY.md contributes no rows this pass"
        return []
    rows: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        found = BULLET_RE.match(line)
        if found:
            rows.append((number, found.group(1).strip()))
    return rows


def _memory_items(home: Path, config: TidyConfig) -> tuple[list[MemoryItem], dict[str, list[str]], dict[str, str], int]:
    """All durable memory items, the row snapshot, the note-file snapshot, and the row total."""
    items: list[MemoryItem] = []
    row_snapshot: dict[str, list[str]] = {}
    memory_snapshot: dict[str, str] = {}
    total_rows = 0
    for bot_dir in _bot_dirs(home, config):
        for kind, path in _memory_files(bot_dir):
            key = f"{bot_dir.name}/{path.relative_to(bot_dir).as_posix()}"
            memory_rel = path.relative_to(bot_dir).as_posix()
            if kind == "note" and any(part.lower() in config.exclude_folders for part in Path(memory_rel).parts):
                continue
            if kind == "row":
                parsed = _rows(path)
                row_snapshot[key] = [digest(text) for _line, text in parsed]
                total_rows += len(parsed)
                for line, text in parsed:
                    if _row_tagged(text, config.exclude_tags):
                        continue
                    items.append(MemoryItem(
                        key=key, bot=bot_dir.name, path=path, line=line,
                        text=text, digest=digest(text), kind="row",
                    ))
            else:
                try:
                    text = path.read_text(encoding="utf-8", errors="ignore")
                except OSError:  # nexgen: allow reason="an unreadable memory note is left out, never guessed at"
                    continue
                memory_snapshot[key] = digest(text)
                if _row_tagged(text, config.exclude_tags) or frontmatter_tags(text) & set(config.exclude_tags):
                    continue
                title = note_title(text, path)
                body = FRONTMATTER_RE.sub("", text, count=1).strip()
                items.append(MemoryItem(
                    key=key, bot=bot_dir.name, path=path, text=title,
                    body=body, digest=digest(text), kind="note",
                ))
    return items, row_snapshot, memory_snapshot, total_rows


def _fresh_rows(items: list[MemoryItem], state: TidyState) -> list[MemoryItem]:
    """Rows whose text was not in the previous snapshot, in file order."""
    return [item for item in items if item.kind == "row" and item.digest not in state.rows.get(item.key, [])]


def _fresh_memory_notes(items: list[MemoryItem], state: TidyState) -> list[MemoryItem]:
    """Memory topic notes whose content the previous snapshot did not have."""
    return [item for item in items if item.kind == "note" and item.digest != state.memory_files.get(item.key)]


def collect(vault: Path, home: Path, config: TidyConfig, state: TidyState, now: datetime | None = None) -> Collected:
    """One scan: what is new or changed, numbered, with sensitive material already removed."""
    now = now or datetime.now(UTC)
    notes = _vault_notes(vault, config)
    items, row_snapshot, memory_snapshot, total_rows = _memory_items(home, config)

    first_run = state.last_run is None
    cutoff = (now - timedelta(days=config.first_run_days)).timestamp()
    new_notes = [
        note for note in notes
        if note.digest != state.notes.get(note.rel) and (not first_run or note.mtime >= cutoff)
    ]
    selected_notes = new_notes[: config.max_notes]
    selected_rows = (_fresh_rows(items, state) + _fresh_memory_notes(items, state))[: config.max_rows]

    for index, item in enumerate(selected_rows, start=1):
        item.ref = f"m{index}"
    for index, note in enumerate(selected_notes, start=1):
        note.ref = f"v{index}"

    note_rels = {note.rel for note in selected_notes}
    broken = [entry for entry in map_scan(vault)["broken"] if entry["source"] in note_rels]
    return Collected(
        rows=selected_rows,
        notes=selected_notes,
        broken=broken,
        all_row_count=total_rows,
        note_snapshot={note.rel: note.digest for note in notes},
        row_snapshot=row_snapshot,
        memory_snapshot=memory_snapshot,
    )
