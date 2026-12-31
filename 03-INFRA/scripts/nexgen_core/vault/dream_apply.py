"""Execute a validated Dreaming plan inside the shared Vault promotion gate."""
from __future__ import annotations

import os
import re
import socket
from collections import Counter
from pathlib import Path, PureWindowsPath

import yaml

from nexgen_core.files import atomic_write_bytes, atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.tools.vault_map import scan
from nexgen_core.vault import audit, dream_known, gate, promote
from nexgen_core.vault.coverage import BACKLOG_NOTE
from nexgen_core.vault.dream_ops import OpError, Operation
from nexgen_core.vault.dream_similarity import SENTENCE_END, blocks
from nexgen_core.vault.dream_sources import FRONTMATTER_RE
from nexgen_core.vault.git_utils import GitCommandError, git


def _path(clone: Path, rel: str) -> Path:
    """Every input and output must be an ordinary Markdown file inside the clone."""
    relative = Path(rel)
    if (relative.suffix != ".md" or PureWindowsPath(rel).anchor
            or any(part.startswith(".") or ":" in part for part in relative.parts)):
        raise OpError(t("Unsafe note path: {path}.", path=rel))
    path = clone
    for part in relative.parts:
        path /= part
        if path.is_symlink() or path.resolve() != path:
            raise OpError(t("Unsafe note path: {path}.", path=rel))
    return path


def _fresh(clone: Path, operation: Operation) -> None:
    """Reject the operation if any of its dependencies changed after review."""
    for rel, expected in operation.fingerprints.items():
        path = _path(clone, rel)
        actual = gate.hash_bytes(path.read_bytes()) if path.is_file() else None
        if actual != expected or (expected is None and path.exists()):
            raise OpError(t("{path} changed after the proposal.", path=rel))


def _write(path: Path, text: str) -> None:
    """Write Markdown only in the disposable clone."""
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, text, newline="\n")


def _markdown(metadata: dict, body: str) -> str:
    """Write safe YAML frontmatter and keep the note body as Markdown."""
    head = yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False)
    return f"---\n{head}---\n\n{body.strip()}\n"


def _archive(clone: Path, source: str, dest: str) -> None:
    """Keep the original note body and mark the moved copy as archived."""
    old, new = _path(clone, source), _path(clone, dest)
    original = old.read_text(encoding="utf-8")
    frontmatter = FRONTMATTER_RE.match(original)
    metadata = yaml.safe_load(frontmatter.group(1)) if frontmatter else {}
    if metadata is not None and not isinstance(metadata, dict):
        raise OpError(t("The note's frontmatter is not a mapping."))
    body = original[frontmatter.end():] if frontmatter else original
    head = yaml.safe_dump({**(metadata or {}), "status": "archive"}, allow_unicode=True, sort_keys=False)
    _write(new, f"---\n{head}---\n{body}")
    old.unlink()


def _append_fact(path: Path, text: str, date: str, authors: list[str]) -> None:
    """Keep the original bytes and append a single dated Markdown list entry."""
    original = path.read_bytes()
    newline = b"\r\n" if b"\r\n" in original else b"\n"
    separator = b""
    if original and not original.endswith(newline * 2):
        separator = newline if original.endswith(newline) else newline * 2
    entry = f"- {date} ({', '.join(authors)}): {text}".encode("utf-8")
    atomic_write_bytes(path, original + separator + entry + newline)


_FENCE = re.compile(r"(```.*?```|~~~.*?~~~)", re.DOTALL)
#: A path or file name, a command, a link: what a summary drops and nobody can guess again.
_HANDLE = re.compile(r"`|\[\[|https?://|\S[/\\]\S|\b[\w-]+\.[a-z]{2,4}\b")


def _units(body: str) -> list[str]:
    """The sentences of a note in order; a code block stays one unit."""
    found = []
    for index, chunk in enumerate(_FENCE.split(body)):
        if index % 2:
            found.append(chunk)
        else:
            found += [part for _, block in blocks(chunk) for part in SENTENCE_END.split(block)]
    return found


def lost(source: str, merged: str) -> list[str]:
    """The sentences of the absorbed note with a date, figure, path, command or link that are not in the result."""
    body = FRONTMATTER_RE.sub("", source, count=1)
    kept = " ".join(merged.split())
    missing = []
    for unit in _units(body):
        flat = " ".join(unit.split())
        dates, numbers = dream_known.values(flat)
        if (dates or numbers or _FENCE.match(unit) or _HANDLE.search(flat)) and flat not in kept:
            missing.append(flat)
    return missing


def merged_text(target: str, body: str, source_rel: str) -> str:
    """The note that stays: its own text, then everything the absorbed one said."""
    return target.rstrip("\n") + "\n\n## " + t("From {note}", note=source_rel) + "\n\n" + body.lstrip("\n")


def _merge_texts(clone: Path, payload: dict) -> tuple[str, str]:
    """The absorbed note's text and what the remaining note would read after the merge."""
    source = _path(clone, payload["source_rel"]).read_text(encoding="utf-8")
    target = _path(clone, payload["target_rel"]).read_text(encoding="utf-8")
    return source, merged_text(target, FRONTMATTER_RE.sub("", source, count=1), payload["source_rel"])


def _edit(clone: Path, operation: Operation) -> None:
    """Perform the approved operation using the validated fields."""
    p = operation.payload
    if operation.kind == "promuovi":
        body = p["body"]
        if p["memory_kind"] == "row" and p["row_text"] not in body:
            body += "\n\n" + p["row_text"]
        _write(_path(clone, p["rel"]), _markdown(
            {"title": p["title"], "tags": p["tags"], "date": p["today"], "source_bot": p["bot"]}, body))
    elif operation.kind == "aggiungi":
        _append_fact(_path(clone, p["rel"]), p["text"], p["today"], p["authors"])
    elif operation.kind == "unisci":
        _write(_path(clone, p["target_rel"]), _merge_texts(clone, p)[1])
        _archive(clone, p["source_rel"], p["dest_rel"])
    elif operation.kind == "archivia":
        _archive(clone, p["rel"], p["dest_rel"])
    elif operation.kind == "collega":
        path = _path(clone, p["rel"])
        _write(path, path.read_text(encoding="utf-8").replace(p["old"], p["new"]))
    else:
        raise OpError(t("Unknown operation."))


def _broken(graph: dict, moved: dict[str, str]) -> Counter:
    """Compare unresolved links at the same logical source even after a move."""
    return Counter((moved.get(item["source"], item["source"]), item["target"])
                   for item in graph["broken"] + graph["archived_broken"])


def _stage_operation(clone: Path, operation: Operation, before: dict) -> dict:
    """Refuse a move with inbound links or an edit that would introduce broken links."""
    moved = dict(operation.moved)
    if any(moved.keys() & set(targets) for targets in before["adjacency"].values()):
        raise OpError(t("Other notes still link to the note being moved."))
    if operation.kind == "unisci":
        missing = lost(*_merge_texts(clone, operation.payload))
        if missing:
            raise OpError(t("The merged note would lose these sentences: {sentences}", sentences=" | ".join(missing)))
    try:
        _edit(clone, operation)
    except OpError as exc:
        raise GitCommandError(str(exc)) from exc
    git(clone, "--literal-pathspecs", "add", "--", *operation.paths)
    after = scan(clone, collect_adjacency=True)
    if _broken(after, {}) - _broken(before, moved):
        git(clone, "--literal-pathspecs", "restore", "--source=HEAD", "--staged", "--worktree", "--",
            *operation.paths)
        raise OpError(t("This change would break a link."))
    if operation.kind == "collega":
        rel = operation.payload["rel"]
        if not (_broken(before, {}) - _broken(after, {})):
            git(clone, "--literal-pathspecs", "restore", "--source=HEAD", "--staged", "--worktree", "--", rel)
            raise OpError(t("The repair does not resolve a broken link."))
    return after


def _execute(clone: Path, operations: list[Operation]) -> list[Operation]:
    """Check all fingerprints against the cloned snapshot, then commit eligible changes."""
    for operation in operations:
        try:
            _fresh(clone, operation)
        except OpError as exc:
            operation.status, operation.reason = "invalid", str(exc)
    graph = scan(clone, collect_adjacency=True)
    committed = []
    for operation in operations:
        if operation.status != "valid":
            continue
        try:
            graph = _stage_operation(clone, operation, graph)
        except OpError as exc:
            operation.status, operation.reason = "invalid", str(exc)
            continue
        subject = f"Dreaming: {operation.kind} {', '.join(operation.paths)} ({socket.gethostname()})"
        git(clone, "commit", "-m", subject)
        operation.commit = promote.clone_head(clone)
        committed.append(operation)
    return committed


def _copy_identity(vault: Path, clone: Path) -> None:
    """Use the Vault's configured author even when its Git settings are repository-local."""
    identity = git(vault, "var", "GIT_AUTHOR_IDENT").strip()
    match = re.fullmatch(r"(.*) <([^<>]+)> \d+ [+-]\d+", identity)
    if not match:
        raise GitCommandError("Could not read Vault Git author")
    git(clone, "config", "user.name", match.group(1))
    git(clone, "config", "user.email", match.group(2))


def apply(vault: Path, state: Path, ledger: Path, stamp: str, base: str, branch: str,
          operations: list[Operation]) -> tuple[dict, int]:
    """Use the same clone audit and fast-forward as groom to update the Vault."""
    if not any(op.status == "valid" for op in operations):
        return {}, 0
    if state.resolve().is_relative_to(vault.resolve()):
        return {"error": t("Dreaming state must be outside the Vault.")}, 1
    clone = gate.prepare_clone(vault, state, stamp)
    try:
        if promote.clone_head(clone) != base:
            raise OpError(t("The Vault changed during Dreaming."))
        _copy_identity(vault, clone)
        _path(clone, BACKLOG_NOTE)
        committed = _execute(clone, operations)
        if not committed:
            promote.remove_promoted_clone(clone)
            return {}, int(any(op.status == "invalid" and op.fingerprints for op in operations))
        request = audit._DreamAuditRequest(
            vault, clone, branch, base, "", state, stamp, "Dreaming", "",
            gate.hash_plan_record(ledger), ledger, ledger, ledger, 0,
            push_if_clean=os.environ.get("GROOM_NOPUSH") != "1",
            expected_paths={path for op in committed for path in op.paths},
        )
        record, code = audit.run_audit(request, output=lambda _line: None)
    except (OSError, GitCommandError, OpError, yaml.YAMLError, ValueError) as exc:
        promote.write_quarantine_marker(clone, type(exc).__name__, stamp)
        return {"error": str(exc) if isinstance(exc, OpError) else type(exc).__name__,
                "clone": str(clone)}, 1
    if record.get("promoted"):
        for operation in committed:
            operation.status = "applied"
    return record, code
