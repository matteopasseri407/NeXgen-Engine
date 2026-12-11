"""Turning one valid operation into one commit, and undoing it when the commit fails.

One job: change the files an operation names, stage only those paths, commit them
alone, and put the tree back exactly as it was if any step refuses. A row leaves
bot memory only after its note is safely committed, and a backup of that file is
kept first.
"""
from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

from nexgen_core.files import atomic_write_text
from nexgen_core.vault.git_utils import GitCommandError, git
from nexgen_core.vault.tidy_config import TidyConfig
from nexgen_core.vault.tidy_ops import Operation

FRONTMATTER_RE = r"---\s*\n.*?\n---\s*\n"


def _without_frontmatter(text: str) -> str:
    """The note's body, so a merge does not bury a second YAML block in the target."""
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2].lstrip("\n")
    return text


def _promoted_note(op: Operation) -> str:
    """The Vault note a bot row becomes."""
    tags = op.payload["tags"]
    lines = ["---", "type: note", "source: bot"]
    if tags:
        lines.append("tags: [" + ", ".join(tags) + "]")
    lines += [f"created: {op.payload['today']}", "---", "", f"# {op.payload['title']}", ""]
    body = str(op.payload["body"]).strip()
    return "\n".join(lines) + "\n" + body + "\n"


def _message(op: Operation) -> str:
    """A commit message a person can read in `git log`."""
    if op.kind == "promuovi":
        return f"vault-tidy: promote {op.refs[0]} -> {op.payload['rel']}"
    if op.kind == "unisci":
        return f"vault-tidy: merge {op.payload['source_rel']} into {op.payload['target_rel']}"
    if op.kind == "archivia":
        return f"vault-tidy: archive {op.payload['rel']} -> {op.payload['dest_rel']}"
    return f"vault-tidy: link {op.payload['rel']} {op.payload['old']} -> {op.payload['new']}"


def _write(path: Path, text: str) -> None:
    """One writer for every Vault file this command touches."""
    atomic_write_text(path, text, newline="\n")


def _change(vault: Path, op: Operation) -> None:
    """Perform the filesystem part of one operation, refusing a collision it did not expect."""
    if op.kind == "promuovi":
        target = vault / op.payload["rel"]
        if target.exists():
            raise FileExistsError(f"{op.payload['rel']} already exists")
        _write(target, _promoted_note(op))
        return
    if op.kind == "archivia":
        source = vault / op.payload["rel"]
        dest = vault / op.payload["dest_rel"]
        if not source.is_file():
            raise FileNotFoundError(f"{op.payload['rel']} is no longer there")
        if dest.exists():
            raise FileExistsError(f"{op.payload['dest_rel']} already exists")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(dest))
        return
    if op.kind == "unisci":
        source = vault / op.payload["source_rel"]
        target = vault / op.payload["target_rel"]
        dest = vault / op.payload["dest_rel"]
        if not source.is_file() or not target.is_file():
            raise FileNotFoundError("a note to merge is no longer there")
        if dest.exists():
            raise FileExistsError(f"{op.payload['dest_rel']} already exists")
        current = target.read_text(encoding="utf-8", errors="ignore")
        addition = f"\n\n## Merged from {op.payload['source_title']}\n\n{_without_frontmatter(source.read_text(encoding='utf-8', errors='ignore')).strip()}\n"
        _write(target, current.rstrip("\n") + addition)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(dest))
        return
    note = vault / op.payload["rel"]
    text = note.read_text(encoding="utf-8", errors="ignore")
    if text.count(op.payload["old"]) != 1:
        raise ValueError(f"{op.payload['old']} no longer appears exactly once")
    _write(note, text.replace(op.payload["old"], op.payload["new"], 1))


def _commit(vault: Path, op: Operation) -> str:
    """Stage exactly this operation's paths and commit them alone."""
    git(vault, "add", "-A", "--", *op.paths)
    git(vault, "commit", "-q", "-m", _message(op), "--", *op.paths)
    return git(vault, "rev-parse", "HEAD").strip()


def _rollback(vault: Path, op: Operation) -> None:
    """Put the tree back after a refused commit: restore, move back, remove what was created."""
    try:
        git(vault, "reset", "-q", "HEAD", "--", *op.paths)
    except GitCommandError:  # nexgen: allow reason="rollback is best effort; the failure that started it is already recorded on the operation"
        pass
    for source, dest in op.moved:
        origin, placed = vault / source, vault / dest
        if placed.exists() and not origin.exists():
            origin.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(placed), str(origin))
    for rel in op.created:
        created = vault / rel
        if created.exists():
            created.unlink()
    if op.modified:
        try:
            git(vault, "checkout", "HEAD", "--", *op.modified)
        except GitCommandError:  # nexgen: allow reason="rollback is best effort; the failure that started it is already recorded on the operation"
            pass


def apply_plan(vault: Path, operations: list[Operation]) -> list[Operation]:
    """Apply every valid operation in order; the first failed commit stops the pass."""
    for operation in operations:
        if operation.status != "valid":
            continue
        try:
            _change(vault, operation)
            operation.commit = _commit(vault, operation)
            operation.status = "applied"
        except (OSError, GitCommandError, ValueError) as exc:
            _rollback(vault, operation)
            operation.status = "failed"
            operation.reason = str(exc)
            break
    return operations


def _memory_path(home: Path, config: TidyConfig, key: str) -> Path:
    """`<bot>/memory/file.md` under this computer's bot root."""
    root = Path(config.bots_root).expanduser() if config.bots_root else home / ".orca" / "bots"
    if not root.is_absolute():
        root = home / root
    return root / key


def remove_promoted_rows(home: Path, config: TidyConfig, operations: list[Operation],
                         backup_dir: Path, output: Callable[[str], object] = print) -> int:
    """After the commits, drop the promoted rows; the backup is what makes that reversible."""
    removed = 0
    by_key: dict[str, list[Operation]] = {}
    for operation in operations:
        if operation.kind == "promuovi" and operation.status == "applied":
            by_key.setdefault(operation.payload["key"], []).append(operation)
    for key, promoted in by_key.items():
        path = _memory_path(home, config, key)
        if not path.is_file():
            continue
        original = path.read_text(encoding="utf-8", errors="ignore")
        backup_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup_dir / key.replace("/", "__"))
        lines = original.splitlines()
        for operation in promoted:
            wanted = "- " + " ".join(operation.payload["row_text"].split())
            for index, line in enumerate(lines):
                if " ".join(line.split()) == wanted:
                    lines.pop(index)
                    removed += 1
                    break
            else:
                output(f"vault-tidy: row not found for {operation.refs[0]} in {key}")
        ending = "\n" if original.endswith("\n") else ""
        _write(path, "\n".join(lines) + ending)
    return removed
