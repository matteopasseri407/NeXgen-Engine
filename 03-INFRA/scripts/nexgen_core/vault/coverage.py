"""Coverage of the approved tranche: what was supposed to be touched, what wasn't.

Extracted from vault_groom_audit.py (release), unchanged in logic:
best-effort parsing of the `| Note | Action | Why |` table that
PROPOSE_PROMPT requires, then a bidirectional check against the files
actually touched by the write pass.
"""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

#: A backticked `.md` path in the Note column. Spaces are part of the name: an Obsidian
#: note called "nota con spazi.md" was not a target at all, so the tranche was rejected.
FILENAME_RE = re.compile(r"`([^`\n]+\.md)`")
NO_ACTION_RE = re.compile(r"nessuna azione|no action", re.IGNORECASE)
# Deliberately broad (matches "archive", "archivia", "archiviare", ...): the
# Action column is free prose, not an enum -- this only decides which
# targets are ELIGIBLE for the archive-move exception below, never coverage
# itself.
ARCHIVE_ACTION_RE = re.compile(r"archivi|archive", re.IGNORECASE)

BACKLOG_NOTE = "99-INDEX/vault-cleanup-backlog.md"


def _under_archive_root(path: str, archive_root: str) -> bool:
    root = PurePosixPath(archive_root.strip("/"))
    p = PurePosixPath(path.strip("/"))
    return p == root or root in p.parents


def _is_archived_shape(name: str, basenames: set[str], stems: set[str]) -> bool:
    """Recognize an archive target by its original or renamed basename."""
    if name in basenames:
        return True
    return any(name.startswith(stem + "-") for stem in stems)


def _archive_moves(added_paths: set[str], archive_root: str, targets: set[str]) -> list[str]:
    """Find added archive paths corresponding to approved archive targets."""
    basenames = {Path(target).name for target in targets}
    stems = {Path(target).stem for target in targets}
    return sorted(
        path for path in added_paths
        if _under_archive_root(path, archive_root)
        and _is_archived_shape(Path(path).name, basenames, stems)
    )


def extract_action_targets(tranche_text: str) -> tuple[set[str], set[str], bool]:
    """Extracts the files the approved tranche commits to touching.

    Rows whose Action column says "no action" don't produce a target (never
    expected in files_touched) but still count as a correctly parsed row
    (third return value), so a tranche that's all "no action" isn't
    confused with one that doesn't parse as a table at all.

    Returns (targets, archive_targets, found_any_row). archive_targets is
    the subset of targets whose row reads as an archive-type action -- the
    only case where the archive-move exception below applies.
    """
    targets: set[str] = set()
    archive_targets: set[str] = set()
    found_any_row = False
    for line in tranche_text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if len(cols) < 2:
            continue
        note_col, action_col = cols[0], cols[1]
        row_targets = FILENAME_RE.findall(note_col)
        is_no_action = bool(NO_ACTION_RE.search(action_col))
        if row_targets or is_no_action:
            found_any_row = True
        if is_no_action:
            continue
        targets.update(row_targets)
        if row_targets and ARCHIVE_ACTION_RE.search(action_col):
            archive_targets.update(row_targets)
    return targets, archive_targets, found_any_row


def check_coverage(
    plan_record: str, files_touched: list[str], added_paths: set[str], archive_root: str
) -> dict:
    """Bidirectional check: every approved target was touched, and no
    out-of-plan file was touched.

    Path-exact on the "the target was touched" side: a target either
    appears verbatim in files_touched or is unaddressed, with no basename
    fallback. The only exception lives on the other side: an ADDED path is
    excused from out_of_scope if it's under `archive_root` AND its
    basename matches that (or the renamed form `<stem>-archive-<date>.md`,
    the playbook's pattern) of a target whose row is archive-type.
    """
    plan_path = Path(plan_record)
    if not plan_path.is_file():
        return {
            "coverage_status": "dirty",
            "unaddressed_targets": ["plan-record-missing"],
            "matched_by_archive_move": [],
            "out_of_scope_targets": [],
        }

    tranche_text = plan_path.read_text(encoding="utf-8")
    targets, archive_targets, found_any_row = extract_action_targets(tranche_text)

    if tranche_text.strip() and not found_any_row:
        return {
            "coverage_status": "unparseable",
            "unaddressed_targets": [],
            "matched_by_archive_move": [],
            "out_of_scope_targets": [],
        }

    matched_by_archive_move = _archive_moves(added_paths, archive_root, archive_targets)
    return check_paths(targets, files_touched, matched_by_archive_move)


def check_paths(targets: set[str], files_touched: list[str], archive_moves: list[str] | None = None) -> dict:
    """Check exact paths for a machine plan, or allow groom's recognized archive moves."""
    touched = set(files_touched)
    unaddressed = sorted(targets - touched)
    extras = {BACKLOG_NOTE, *archive_moves} if archive_moves is not None else set()
    out_of_scope = sorted(touched - targets - extras)
    return {
        "coverage_status": "dirty" if unaddressed or out_of_scope else "clean",
        "unaddressed_targets": unaddressed,
        "matched_by_archive_move": archive_moves or [],
        "out_of_scope_targets": out_of_scope,
    }
