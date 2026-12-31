"""The operations Dreaming may propose, checked before anything is touched.

One job: turn the model's JSON array into a plan of operations, each either valid
(with the exact Vault paths it will change) or refused with a plain reason. No
file is written here and no model is called: the plan is the boundary between
what a model suggested and what the engine is allowed to do.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath

from nexgen_core.errors import NexgenError
from nexgen_core.i18n import t
from nexgen_core.vault import dream_known
from nexgen_core.vault.coverage import BACKLOG_NOTE
from nexgen_core.vault.dream_config import DreamConfig
from nexgen_core.vault.dream_sources import (
    Collected, MemoryItem, NoteItem, digest, frontmatter_tags, note_title, path_excluded, vault_notes,
)
from nexgen_core.vault.dream_similarity import Sentence, sentences

OP_ALIASES = {
    "promuovi": "promuovi", "promote": "promuovi",
    "aggiungi": "aggiungi", "append": "aggiungi",
    "unisci": "unisci", "merge": "unisci",
    "archivia": "archivia", "archive": "archivia",
    "collega": "collega", "link": "collega",
    "conflitto": "conflitto", "conflict": "conflitto",
}
WIKILINK_RE = re.compile(r"^\[\[([^\]|#]+)(?:#[^\]]*)?(?:\|[^\]]*)?\]\]$")
NON_WORD_RE = re.compile(r"[^a-z0-9]+")
MAX_TAGS = 8
MAX_TITLE = 120


class DreamReplyError(NexgenError, ValueError):
    """The model did not answer with a JSON array of operations."""


class OpError(ValueError):
    """One operation cannot be applied as written."""


class OpConflict(OpError):
    """The Vault and the proposal give two versions; nothing is written, both are reported."""

    def __init__(self, proposed: str, recorded: Sentence, target: str):
        super().__init__(t("The Vault says something else in {note}.", note=recorded.rel))
        self.target = target
        self.versions = {"proposed": proposed, "recorded": recorded.text, "note": recorded.rel}


@dataclass
class Operation:
    """One suggested change and its verdict."""

    kind: str = ""
    status: str = "valid"  # valid | invalid | conflict | skipped | applied | failed
    reason: str = ""
    refs: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    created: tuple[str, ...] = ()
    modified: tuple[str, ...] = ()
    moved: tuple[tuple[str, str], ...] = ()
    payload: dict = field(default_factory=dict)
    commit: str = ""
    fingerprints: dict[str, str | None] = field(default_factory=dict)
    why: str = ""

    @property
    def label(self) -> str:
        """How a report names it: the operation and the refs it touched."""
        return f"{self.kind} {' '.join(self.refs)}".strip()


def parse_reply(text: str) -> list[dict]:
    """The array the model returned; a code fence around it is tolerated, prose is not."""
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise DreamReplyError(t("the reply is not JSON ({reason} at line {line})",
                                reason=exc.msg, line=exc.lineno)) from exc
    if not isinstance(data, list):
        raise DreamReplyError(t("the reply must be a JSON array"))
    return [item if isinstance(item, dict) else {"op": "", "value": item} for item in data]


def _slug(title: str) -> str:
    """A file name that survives Windows, macOS and Linux."""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    slug = NON_WORD_RE.sub("-", plain.lower()).strip("-")[:60].strip("-")
    return slug or "promoted-memory"


def _title_from(item: MemoryItem) -> str:
    """A title the row itself supports: its first words, never an invented one."""
    words = " ".join(item.text.split()).strip("# ").split()
    title = " ".join(words[:10])[:MAX_TITLE].strip()
    return title or item.text[:MAX_TITLE] or item.key


def _clean_tags(value: object) -> list[str]:
    """Tags safe for a frontmatter list, deduplicated, at most eight."""
    if not isinstance(value, (list, tuple)):
        return []
    tags: list[str] = []
    for item in value:
        tag = re.sub(r"[^a-z0-9_-]+", "-", str(item).lower().lstrip("#")).strip("-")
        if tag and tag not in tags:
            tags.append(tag)
    return tags[:MAX_TAGS]


def _ref(value: object) -> str:
    """A reference as the prompt spells it."""
    return str(value or "").strip().lower()


_MEMORY_PATH_RE = re.compile(
    r"(?i)(?<![a-z0-9_.-])(?:"
    r"(?:[\w.~-]+[/\\])*\.orca[/\\]bots(?:[/\\][\w.~-]+)+"
    r"|(?:[\w.~-]+[/\\])*memory[/\\][\w.-]+\.md"
    r")")


def _target_problem(value: object) -> str | None:
    """A raw target that names bot memory or leaves the Vault is refused before lookup."""
    raw = str(value or "").strip().strip("\"'`")
    if not raw:
        return None
    link = WIKILINK_RE.match(raw)
    cleaned = (link.group(1) if link else raw).strip().replace("\\", "/")
    lowered = cleaned.casefold()
    parts = [part for part in PurePosixPath(lowered).parts if part not in ("", ".", "/")]
    if (parts and parts[-1] == "memory.md") or ".orca/bots/" in lowered:
        return t("The target is a bot's private memory file.")
    if (cleaned.startswith("~") or PureWindowsPath(cleaned).anchor or PurePosixPath(cleaned).is_absolute()
            or ".." in parts or bool(parts and ":" in parts[0])):
        return t("The target path is outside the Vault.")
    return None


def _content_problem(text: str) -> str | None:
    """Refuse text that ends with a private memory path or leaves at most three words after one."""
    if not _MEMORY_PATH_RE.search(text):
        return None
    end = len(text)
    while end and (text[end - 1].isspace() or text[end - 1] == "`"
                   or unicodedata.category(text[end - 1])[0] in "PZ"):
        end -= 1
    trimmed = text[:end]
    if any(match.end() == len(trimmed) for match in _MEMORY_PATH_RE.finditer(trimmed)):
        return t("This fact only points to a bot's private memory file.")
    remainder = _MEMORY_PATH_RE.sub(" ", text)
    if len(re.findall(r"[^\W_]+", remainder)) <= 3:
        return t("This fact only points to a bot's private memory file.")
    return None


def _normalize_fact(text: str) -> str:
    """Lowercase text with punctuation and repeated whitespace turned into single spaces."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    plain = "".join(" " if unicodedata.category(char)[0] in "PZ" or char.isspace() else char
                    for char in folded)
    return " ".join(plain.split())


def _refuse_known(fact: str, target: str, said: list[Sentence]) -> None:
    """Refuse a fact some eligible note already states, or states with another date or number."""
    plain = _normalize_fact(fact)
    repeated = next((s for s in said if s.rel == target and plain and plain in _normalize_fact(s.text)), None)
    verdict = dream_known.judge(fact, said)
    if repeated or (verdict and not verdict.conflict):
        rel = target if repeated else verdict.sentence.rel
        if rel == target:
            raise OpError(t("This fact is already in the target note."))
        raise OpError(t("This fact is already in {note}.", note=rel))
    if verdict:
        raise OpConflict(fact, verdict.sentence, target)


def _note_index(vault: Path, config: DreamConfig) -> dict[str, str]:
    """Every note the model may link to, keyed by path, stem and title."""
    index: dict[str, str] = {}
    for path in sorted(vault.rglob("*.md")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(vault).as_posix()
        if path_excluded(rel, config):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:  # nexgen: allow reason="an unreadable note is not offered as a link target"
            continue
        if frontmatter_tags(text) & set(config.exclude_tags):
            continue
        keys = {
            rel.lower(), rel.removesuffix(".md").lower(), path.stem.lower(),
            NON_WORD_RE.sub(" ", note_title(text, path).lower()).strip(),
        }
        for key in keys:
            if key:
                previous = index.setdefault(key, rel)
                if previous != rel:
                    index[key] = ""
    return index


def _resolve_target(target: str, index: dict[str, str]) -> str | None:
    """The note a wikilink target names, or None when nothing matches."""
    cleaned = target.replace("\\", "/").strip().lstrip("./")
    for key in (cleaned.lower(), cleaned.removesuffix(".md").lower(),
                NON_WORD_RE.sub(" ", Path(cleaned).stem.lower()).strip()):
        if key and key in index:
            return index[key] or None
    return None


def _promote(entry: dict, items: dict[str, MemoryItem], vault: Path, config: DreamConfig, today: str,
             seen: set[str], said: list[Sentence]) -> Operation:
    """Copy a memory candidate into a new Vault note."""
    ref = _ref(entry.get("ref"))
    item = items.get(ref)
    if item is None:
        raise OpError(t("Unknown row reference."))
    title = " ".join(str(entry.get("title") or "").split())[:MAX_TITLE] or _title_from(item)
    rel = (PurePosixPath(config.promote_folder) / f"{_slug(title)}.md").as_posix()
    if path_excluded(rel, config):
        raise OpError(t("This note is outside the plan."))
    if rel in seen:
        raise OpError(t("Two operations write the same note."))
    if (vault / rel).exists():
        raise OpError(t("{path} already exists", path=rel))
    body = str(entry.get("text") or "").strip() or item.body or item.text
    problem = _content_problem(body)
    if problem:
        raise OpError(problem)
    _refuse_known(body, rel, said)
    return Operation(
        kind="promuovi", refs=(ref,), paths=(rel,), created=(rel,),
        payload={"rel": rel, "title": title, "tags": _clean_tags(entry.get("tags")), "body": body,
                 "bot": item.bot, "row_text": item.text, "memory_kind": item.kind,
                 "today": today},
    )


def _append(entry: dict, item: MemoryItem, targets: dict[str, str], today: str,
            said: list[Sentence]) -> Operation:
    """Add a single attributed line to a note actually shown to the model."""
    problem = _target_problem(entry.get("target"))
    if problem:
        raise OpError(problem)
    target = _ref(entry.get("target"))
    rel = targets.get(target)
    if rel is None:
        raise OpError(t("The target note was not shown for this fact."))
    text = entry.get("text")
    if not isinstance(text, str) or not text.strip():
        raise OpError(t("An append operation needs text."))
    joined = " ".join(text.split())
    problem = _content_problem(joined)
    if problem:
        raise OpError(problem)
    _refuse_known(joined, rel, said)
    return Operation(
        kind="aggiungi", refs=(item.ref,), paths=(rel,), modified=(rel,),
        payload={"rel": rel, "text": joined, "authors": item.authors, "today": today},
    )


def _conflict(entry: dict, item: MemoryItem, targets: dict[str, str], said: list[Sentence]) -> Operation:
    """The model saw two versions itself: quote the sentence it points at, write nothing."""
    rel = targets.get(_ref(entry.get("target")))
    recorded = rel and dream_known.closest(item.text, [s for s in said if s.rel == rel])
    if not recorded:
        raise OpError(t("The target note was not shown for this fact."))
    raise OpConflict(item.text, recorded, rel)


def _merge(entry: dict, notes: dict[str, NoteItem], vault: Path, config: DreamConfig,
           seen: set[str]) -> Operation:
    """One note is absorbed by another, then archived: the Vault keeps its history."""
    source = notes.get(_ref(entry.get("source")))
    target = notes.get(_ref(entry.get("target")))
    if source is None or target is None:
        raise OpError(t("Unknown note reference."))
    if source.rel == target.rel:
        raise OpError(t("The source and target are the same note."))
    dest = (PurePosixPath(config.archive_root) / source.rel).as_posix()
    if dest in seen:
        raise OpError(t("Two operations write the same archive path."))
    if (vault / dest).exists():
        raise OpError(t("{path} already exists", path=dest))
    return Operation(
        kind="unisci", refs=(_ref(entry.get("source")), _ref(entry.get("target"))),
        paths=(source.rel, target.rel, dest), modified=(target.rel,), moved=((source.rel, dest),),
        payload={"source_rel": source.rel, "target_rel": target.rel, "dest_rel": dest},
    )


def _archive(entry: dict, notes: dict[str, NoteItem], vault: Path, config: DreamConfig,
             seen: set[str]) -> Operation:
    """A note moves under the archive root; nothing is deleted."""
    ref = _ref(entry.get("ref"))
    note = notes.get(ref)
    if note is None:
        raise OpError(t("Unknown note reference."))
    if note.rel == config.archive_root or note.rel.startswith(config.archive_root + "/"):
        raise OpError(t("The note is already archived."))
    dest = (PurePosixPath(config.archive_root) / note.rel).as_posix()
    if dest in seen:
        raise OpError(t("Two operations write the same archive path."))
    if (vault / dest).exists():
        raise OpError(t("{path} already exists", path=dest))
    return Operation(
        kind="archivia", refs=(ref,), paths=(note.rel, dest), moved=((note.rel, dest),),
        payload={"rel": note.rel, "dest_rel": dest},
    )


def _link(entry: dict, notes: dict[str, NoteItem], index: dict[str, str]) -> Operation:
    """One dead wikilink is pointed at a note that exists."""
    ref = _ref(entry.get("ref"))
    note = notes.get(ref)
    if note is None:
        raise OpError(t("Unknown note reference."))
    old = str(entry.get("old") or "").strip()
    new = str(entry.get("new") or "").strip()
    if not WIKILINK_RE.match(old) or not WIKILINK_RE.match(new):
        raise OpError(t("The old and new destinations must be [[wikilinks]]."))
    problem = _target_problem(new)
    if problem:
        raise OpError(problem)
    if old not in note.text:
        raise OpError(t("{link} does not appear in {note}.", link=old, note=note.rel))
    target = _resolve_target(WIKILINK_RE.match(new).group(1), index)
    if target is None:
        raise OpError(t("{link} does not name an existing note", link=new))
    return Operation(
        kind="collega", refs=(ref,), paths=(note.rel,), modified=(note.rel,),
        payload={"rel": note.rel, "old": old, "new": new, "target": target},
    )


def _build(entry: dict, kind: str, items: dict[str, MemoryItem], collected: Collected,
           notes: dict[str, NoteItem], index: dict[str, str], vault: Path, config: DreamConfig,
           today: str, seen: set[str], said: list[Sentence]) -> Operation:
    """Dispatch one entry to its validator."""
    if kind == "promuovi":
        return _promote(entry, items, vault, config, today, seen, said)
    if kind in ("aggiungi", "conflitto"):
        ref = _ref(entry.get("ref"))
        if ref not in items:
            raise OpError(t("Unknown row reference."))
        targets = {ref: note.rel for ref, note in notes.items()}
        targets.update({note.ref: note.rel for note in collected.related.get(ref, ())})
        if kind == "conflitto":
            return _conflict(entry, items[ref], targets, said)
        return _append(entry, items[ref], targets, today, said)
    if kind == "unisci":
        return _merge(entry, notes, vault, config, seen)
    if kind == "archivia":
        return _archive(entry, notes, vault, config, seen)
    return _link(entry, notes, index)


def plan(entries: list[dict], collected: Collected, vault: Path, config: DreamConfig,
         today: str, *, previous: Sequence[Operation] = ()) -> list[Operation]:
    """Every entry gets a verdict; limits are counted over the valid ones only."""
    items = {item.ref: item for item in collected.rows}
    notes = {note.ref: note for note in collected.notes}
    index = _note_index(vault, config) if any(_ref(e.get("op")) in ("link", "collega") for e in entries) else {}
    broken = {(entry["source"], entry["target"]) for entry in collected.broken}
    adds = any(OP_ALIASES.get(_ref(e.get("op"))) in ("promuovi", "aggiungi", "conflitto") for e in entries)
    said = [s for note in vault_notes(vault, config) for s in sentences(note)] if adds else []
    operations = list(previous)
    valid = [op for op in previous if op.status == "valid"]
    used = {ref for op in valid for ref in op.refs}
    seen_paths = {path for op in valid for path in op.paths}
    appended = {path for op in valid if op.kind == "aggiungi" for path in op.paths}
    valid_count = len(valid)
    for entry in entries:
        kind = OP_ALIASES.get(_ref(entry.get("op")))
        if kind is None:
            operations.append(Operation(status="invalid", reason=t("Unknown operation.")))
            continue
        try:
            operation = _build(entry, kind, items, collected, notes, index, vault, config, today, seen_paths, said)
            _bind(operation, entry, collected, vault, broken)
        except OpConflict as exc:
            operations.append(Operation(kind="conflitto", refs=(_ref(entry.get("ref")),), paths=(exc.target,),
                                        status="conflict", reason=str(exc), payload=exc.versions))
            continue
        except OpError as exc:
            refs = tuple(_ref(entry.get(key)) for key in ("ref", "source", "target") if entry.get(key))
            paths = tuple(notes[ref].rel if ref in notes else items[ref].key for ref in refs if ref in notes or ref in items)
            operations.append(Operation(kind=kind, refs=refs, paths=paths, status="invalid", reason=str(exc)))
            continue
        overlapping = seen_paths & set(operation.paths)
        if kind == "aggiungi":
            overlapping -= appended
        if used & set(operation.refs) or overlapping:
            # refused for the company it keeps, not on its merits: not a decision to remember
            operation.status, operation.reason = "invalid", t("The plan reuses a note or memory reference.")
            operation.fingerprints = {}
            operations.append(operation)
            continue
        if valid_count >= config.max_operations:
            operation.status, operation.reason = "skipped", t("The operation limit was reached.")
            operations.append(operation)
            continue
        used.update(operation.refs)
        seen_paths.update(operation.paths)
        valid_count += 1
        if kind == "aggiungi":
            appended.update(operation.paths)
        operations.append(operation)
    return operations


def _bind(operation: Operation, entry: dict, collected: Collected, vault: Path, broken: set[tuple[str, str]]) -> None:
    """Bind the plan to every Vault path it reads or writes, including absent destinations."""
    snapshot = collected.note_snapshot
    expected_absent = set(operation.created) | {dest for _, dest in operation.moved}
    for path in operation.paths:
        if path == BACKLOG_NOTE or (path not in expected_absent and path not in snapshot):
            raise OpError(t("This note is outside the plan."))
        operation.fingerprints[path] = None if path in expected_absent else snapshot[path]
    if operation.kind == "collega":
        payload = operation.payload
        old_target = WIKILINK_RE.fullmatch(payload["old"]).group(1).strip()
        if (payload["rel"], old_target) not in broken:
            raise OpError(t("The old link is not broken."))
        target = payload["target"]
        operation.fingerprints[target] = snapshot.get(target) or digest((vault / target).read_text(encoding="utf-8"))
    operation.why = " ".join(str(entry.get("why") or "").split())[:240]
