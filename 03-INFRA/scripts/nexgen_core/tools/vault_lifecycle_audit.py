#!/usr/bin/env python3
"""Read-only lifecycle audit for the KnowledgeVault.

Flags notes that are likely stale, oversized, missing metadata, or historical,
plus ad-hoc agent handoff notes (AGENTS.md: "must be explicitly deleted by
the receiving agent once the task is complete") still sitting in the vault --
this is the audit's only line of sight on those, since the gardener
(vault-groom.sh/.ps1) never leaves the vault root and can't see them either.
It never edits files and it never reads decrypted secrets.
"""

from __future__ import annotations

import argparse
import os
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.paths import resolve_vault_data

ROOT = resolve_vault_data().resolve()
SKIP_DIRS = {".git", ".obsidian"}
SKIP_REL_DIRS = {
    "99-SECRETS/plaintext",
    "99-SECRETS/tmp",
}
DEFAULT_GENERATED_DIRS = (
    "03-INFRA/n8n-backup",
)
DEFAULT_NO_FRONTMATTER_PREFIXES = (
    "03-INFRA/agent-universal-layer/instructions/",
)
RELAXED_PREFIXES_FILE = "99-INDEX/vault-lifecycle-relaxed-prefixes.txt"
GENERATED_DIRS_FILE = "99-INDEX/vault-lifecycle-generated-dirs.txt"
HISTORICAL_HINTS = re.compile(
    r"(historical version|historical note|historical log|superseded|deprecated|"
    r"outdated|not canonical|do not use|legacy|retired|obsolete)",
    re.IGNORECASE,
)

# Ad-hoc agent handoff notes (see the "Cheap Model Handoff Template") are
# meant to be short-lived: created for one step, deleted by the receiving
# agent once done. Two independent markers, not one, to keep false positives
# low -- a note that merely mentions "handoff" in passing shouldn't match.
HANDOFF_TEMPLATE_PATH = "03-INFRA/agent-universal-layer/templates/cheap-model-handoff.md"
HANDOFF_HEADING = re.compile(r"^##\s+Handoff\s*$", re.MULTILINE)
HANDOFF_SCOPE_HINT = re.compile(
    r"^###\s+Scope\s*$|^\s*(Read only|May edit only|Do not touch):", re.MULTILINE
)


@dataclass
class Note:
    path: Path
    rel: str
    lines: list[str]
    frontmatter: dict[str, str]
    has_frontmatter: bool

    @property
    def line_count(self) -> int:
        return len(self.lines)


def parse_note(path: Path) -> Note:
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    frontmatter: dict[str, str] = {}
    has_frontmatter = False
    if lines and lines[0].strip() == "---":
        try:
            end = lines[1:].index("---") + 1
            has_frontmatter = True
        except ValueError:
            end = 0
        if has_frontmatter:
            for line in lines[1:end]:
                match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
                if match:
                    frontmatter[match.group(1)] = match.group(2).strip().strip('"').strip("'")
    rel = path.relative_to(ROOT).as_posix()
    return Note(path=path, rel=rel, lines=lines, frontmatter=frontmatter, has_frontmatter=has_frontmatter)


def iter_notes() -> list[Note]:
    notes: list[Note] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        rel_dir = Path(dirpath).relative_to(ROOT).as_posix()
        dirnames[:] = [
            d
            for d in dirnames
            if d not in SKIP_DIRS
            and (f"{rel_dir}/{d}".lstrip("./") not in SKIP_REL_DIRS)
        ]
        for filename in filenames:
            if not filename.endswith(".md"):
                continue
            notes.append(parse_note(Path(dirpath) / filename))
    return sorted(notes, key=lambda n: n.rel)


def parse_note_date(note: Note) -> date | None:
    value = note.frontmatter.get("last_reviewed") or note.frontmatter.get("last_updated")
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def dir_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return total
    for child in path.rglob("*"):
        if child.is_file():
            total += child.stat().st_size
    return total


def human_size(size: int) -> str:
    units = ["B", "K", "M", "G"]
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f}{unit}" if unit != "B" else f"{int(value)}B"
        value /= 1024
    return f"{size}B"


def normalize_prefix(value: str) -> str | None:
    prefix = value.strip()
    if not prefix or prefix.startswith("#"):
        return None
    prefix = prefix.replace("\\", "/").strip("/")
    if not prefix:
        return None
    return f"{prefix}/"


def normalize_relpath(value: str) -> str | None:
    rel = value.strip()
    if not rel or rel.startswith("#"):
        return None
    rel = rel.replace("\\", "/").strip("/")
    return rel or None


def load_relaxed_prefixes(root: Path = ROOT) -> tuple[str, ...]:
    """Per-vault prefixes allowed to use local frontmatter schemas.

    The public engine ships no private workflow assumptions. A private
    vault can opt into relaxed checks with VAULT_LIFECYCLE_RELAXED_PREFIXES
    or with 99-INDEX/vault-lifecycle-relaxed-prefixes.txt.
    """
    prefixes: list[str] = []

    env_value = os.environ.get("VAULT_LIFECYCLE_RELAXED_PREFIXES", "")
    for raw in env_value.split(os.pathsep):
        prefix = normalize_prefix(raw)
        if prefix:
            prefixes.append(prefix)

    config_path = root / RELAXED_PREFIXES_FILE
    if config_path.is_file():
        for raw in config_path.read_text(encoding="utf-8", errors="replace").splitlines():
            prefix = normalize_prefix(raw)
            if prefix:
                prefixes.append(prefix)

    return tuple(dict.fromkeys(prefixes))


def load_generated_dirs(root: Path = ROOT) -> tuple[str, ...]:
    dirs: list[str] = list(DEFAULT_GENERATED_DIRS)

    env_value = os.environ.get("VAULT_LIFECYCLE_GENERATED_DIRS", "")
    for raw in env_value.split(os.pathsep):
        rel = normalize_relpath(raw)
        if rel:
            dirs.append(rel)

    config_path = root / GENERATED_DIRS_FILE
    if config_path.is_file():
        for raw in config_path.read_text(encoding="utf-8", errors="replace").splitlines():
            rel = normalize_relpath(raw)
            if rel:
                dirs.append(rel)

    return tuple(dict.fromkeys(dirs))


def is_relaxed(note: Note, prefixes: tuple[str, ...]) -> bool:
    return bool(prefixes) and note.rel.startswith(prefixes)


def print_section(title: str, rows: list[str], limit: int) -> None:
    print(f"\n## {title}")
    if not rows:
        print(t("OK"))
        return
    for row in rows[:limit]:
        print(row)
    remaining = len(rows) - limit
    if remaining > 0:
        print(t("... +{remaining} more", remaining=remaining))


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    """Parse the read-only audit options."""
    parser = argparse.ArgumentParser(prog="nexgen vault lifecycle", description=t("Read-only KnowledgeVault lifecycle audit."))
    parser.add_argument("--today", default=date.today().isoformat(), help=t("YYYY-MM-DD, defaults to today."))
    parser.add_argument("--stale-days", type=int, default=60)
    parser.add_argument("--large-lines", type=int, default=300)
    parser.add_argument("--limit", type=int, default=40)
    return parser.parse_args(argv)


def _is_handoff(note: Note) -> bool:
    """Detect an ad-hoc handoff without flagging its template."""
    if note.rel == HANDOFF_TEMPLATE_PATH:
        return False
    body = "\n".join(note.lines)
    return bool(HANDOFF_HEADING.search(body) and HANDOFF_SCOPE_HINT.search(body))


def _audit_inputs(args):
    """Load the audit date, notes and configured path exclusions."""
    today = datetime.strptime(args.today, "%Y-%m-%d").date()
    notes = iter_notes()
    relaxed_prefixes = load_relaxed_prefixes()
    generated_dirs = load_generated_dirs()
    no_frontmatter_prefixes = DEFAULT_NO_FRONTMATTER_PREFIXES + tuple(f"{rel}/" for rel in generated_dirs)
    return today, notes, relaxed_prefixes, generated_dirs, no_frontmatter_prefixes


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    today, notes, relaxed_prefixes, generated_dirs, no_frontmatter_prefixes = _audit_inputs(args)

    no_frontmatter: list[str] = []
    missing_status: list[str] = []
    missing_type: list[str] = []
    missing_date: list[str] = []
    status_other: list[str] = []
    stale: list[tuple[int, str]] = []
    large: list[tuple[int, str]] = []
    historical: list[str] = []
    handoff: list[str] = []

    status_counts: dict[str, int] = {}
    for note in notes:
        if _is_handoff(note):
            handoff.append(note.rel)

        if not note.has_frontmatter:
            if note.line_count >= args.large_lines:
                large.append((note.line_count, note.rel))
            if not note.rel.startswith(no_frontmatter_prefixes):
                no_frontmatter.append(note.rel)
            continue

        status = note.frontmatter.get("status")
        if note.line_count >= args.large_lines and status != "archive":
            large.append((note.line_count, note.rel))

        if status:
            status_counts[status] = status_counts.get(status, 0) + 1
            if status not in {"active", "archive", "draft"} and not is_relaxed(note, relaxed_prefixes):
                status_other.append(f"{status}\t{note.rel}")
        else:
            missing_status.append(note.rel)

        if "type" not in note.frontmatter and not is_relaxed(note, relaxed_prefixes):
            missing_type.append(note.rel)

        note_date = parse_note_date(note)
        if note_date is None:
            if not is_relaxed(note, relaxed_prefixes):
                missing_date.append(note.rel)
        else:
            age = (today - note_date).days
            if age >= args.stale_days and status != "archive":
                stale.append((age, f"{age}d\t{note_date.isoformat()}\t{note.rel}"))

        head = "\n".join(note.lines[:60])
        if status != "archive" and HISTORICAL_HINTS.search(head):
            historical.append(note.rel)

    _print_report(today, notes, relaxed_prefixes, generated_dirs, status_counts,
                  no_frontmatter, missing_status, missing_type, missing_date,
                  status_other, stale, large, historical, handoff, args.limit)
    return 0


def _print_report(today, notes, relaxed_prefixes, generated_dirs, status_counts,
                  no_frontmatter, missing_status, missing_type, missing_date,
                  status_other, stale, large, historical, handoff, limit) -> None:
    """Print the collected audit findings in their existing order."""
    print(t("KnowledgeVault lifecycle audit"))
    print(t("Date: {date}", date=today.isoformat()))
    print(t("Markdown notes: {count}", count=len(notes)))
    if relaxed_prefixes:
        print(t("Relaxed prefixes: {names}", names=", ".join(relaxed_prefixes)))
    if generated_dirs:
        print(t("Generated dirs: {names}", names=", ".join(generated_dirs)))
    print(t("Status counts: {counts}", counts=", ".join(f"{k}={v}" for k, v in sorted(status_counts.items())) if status_counts else t("none")))

    payload_rows = []
    for rel in generated_dirs:
        payload_rows.append(f"{human_size(dir_size(ROOT / rel))}\t{rel}")
    print_section(t("Generated or bulky payloads"), payload_rows, limit)
    print_section(t("No frontmatter outside accepted generated paths"), no_frontmatter, limit)
    print_section(t("Missing status"), missing_status, limit)
    print_section(t("Missing type outside relaxed prefixes"), missing_type, limit)
    print_section(t("Missing review/update date outside relaxed prefixes"), missing_date, limit)
    print_section(t("Non-standard status outside relaxed prefixes"), status_other, limit)
    print_section(t("Stale by review date"), [row for _, row in sorted(stale, reverse=True)], limit)
    print_section(t("Large notes"), [t("{lines} lines", lines=lines) + "\t" + rel for lines, rel in sorted(large, reverse=True)], limit)
    print_section(t("Historical or superseded hints near top"), historical, limit)
    print_section(t("Handoff notes still in the vault (delete once the task is done, per AGENTS.md)"), handoff, limit)

    print("\n" + t("This is an audit list, not an automatic deletion list."))


if __name__ == "__main__":
    raise SystemExit(main())
