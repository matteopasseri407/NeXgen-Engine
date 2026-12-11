"""Execute a validated Dreaming plan inside the shared Vault promotion gate."""
from __future__ import annotations

import os
import re
import socket
import subprocess
from collections import Counter
from pathlib import Path, PureWindowsPath

import yaml

from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.processes import no_window_kwargs
from nexgen_core.tools.vault_map import scan
from nexgen_core.vault import audit, gate, promote
from nexgen_core.vault.coverage import BACKLOG_NOTE
from nexgen_core.vault.dream_ops import OpError, Operation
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


def _edit(clone: Path, operation: Operation) -> None:
    """Perform the four fixed operations using the validated fields."""
    p = operation.payload
    if operation.kind == "promuovi":
        body = p["body"]
        if p["memory_kind"] == "row" and p["row_text"] not in body:
            body += "\n\n" + p["row_text"]
        _write(_path(clone, p["rel"]), _markdown(
            {"title": p["title"], "tags": p["tags"], "date": p["today"], "source_bot": p["bot"]}, body))
    elif operation.kind == "unisci":
        source = _path(clone, p["source_rel"])
        target = _path(clone, p["target_rel"])
        body = FRONTMATTER_RE.sub("", source.read_text(encoding="utf-8"), count=1)
        _write(target, target.read_text(encoding="utf-8").rstrip("\n")
               + "\n\n## " + t("From {note}", note=p["source_rel"]) + "\n\n" + body.lstrip("\n"))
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


def _forget(operation: Operation) -> None:
    """Ask the local bot manager after promotion, keeping memory on refusal."""
    p = operation.payload
    if p["memory_kind"] != "row":
        return
    outcomes = []
    for bot in p["forget_bots"]:
        command = ["orca", "bot", "memory", "forget", "--environment", "local", "--bot", bot, "--fact", p["row_text"]]
        try:
            done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
                                  check=False, **no_window_kwargs())
            outcomes.append(done.returncode == 0)
        except (OSError, subprocess.TimeoutExpired):
            outcomes.append(False)
    operation.memory = "forgotten" if outcomes and all(outcomes) else "retained"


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
    """Use the same clone audit and fast-forward as groom, then reconcile bot memory."""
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
            if operation.kind == "promuovi":
                _forget(operation)
    return record, code
