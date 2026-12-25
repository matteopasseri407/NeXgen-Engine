"""The promotion gate: the only road into the real vault and its remotes.

Called AFTER the write pass has returned (successfully or not -- see
`write_exit_code`). The write pass never runs against the real vault: it
runs inside the `origin`-less clone that `gate.prepare_clone` prepared.
This module decides whether that clone deserves to become the real vault:

1. Audits the CLONE, not the vault: clean working tree, history since
   `base` a linear first-parent chain (zero merge commits), clean coverage
   (see `coverage.py`, read through `promote.py`).
2. On a clean audit, checks freshness (the real vault's HEAD must still be
   exactly `base`), then PROMOTES: fetches the clone's exact OID into the
   real vault and fast-forwards onto it. No re-execution: the audited OID
   is moved, never re-derived.
3. Groom records and publishes after the fast-forward. Dreaming prepares its
   register in the clone and publishes the audited OID before updating the
   local branch, so a refused push leaves that branch unchanged.

On ANY audit failure the real vault is never touched: the clone stays in
place with a quarantine marker.
"""
from __future__ import annotations

import sys
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.lock import LockTimeoutError, host_mutation
from nexgen_core.vault import promote
from nexgen_core.vault.coverage import BACKLOG_NOTE, check_coverage, check_paths
from nexgen_core.vault.git_utils import GitCommandError, git

EXIT_OK = 0
EXIT_INTERNAL_OR_PUBLISH_FAILED = 1
EXIT_AUDIT_BLOCKED = 4
EXIT_STALE = 5


@dataclass
class AuditRequest:
    vault: Path
    clone: Path
    branch: str
    base: str
    archive_root: str
    state_dir: Path
    timestamp: str
    runner: str
    model: str
    tranche_sha256: str
    plan_record: Path
    propose_log: Path
    write_log: Path
    write_exit_code: int
    push_if_clean: bool = False
    engine_scripts: Path | None = None


@dataclass
class _DreamAuditRequest(AuditRequest):
    """The structured plan's exact write boundary, with the original groom request intact."""

    expected_paths: set[str] = field(default_factory=set)


def _new_record(request: AuditRequest) -> dict:
    return {
        "timestamp": request.timestamp,
        "runner": request.runner,
        "model": request.model,
        "vault": str(request.vault),
        "clone": str(request.clone),
        "base": request.base,
        "tranche_sha256": request.tranche_sha256,
        "plan_record": str(request.plan_record),
        "propose_log": str(request.propose_log),
        "write_log": str(request.write_log),
        "write_exit_code": request.write_exit_code,
        "commits": [],
        "files_touched": [],
        "promoted": False,
        "pushed": False,
    }


def _block(record: dict, request: AuditRequest, reason: str, exit_code: int, *, output) -> tuple[dict, int]:
    record["blocked_reason"] = reason
    promote.write_quarantine_marker(request.clone, reason, request.timestamp)
    promote.print_quarantine_summary(request.clone, reason, output=output)
    return record, exit_code


@dataclass
class _CloneAudit:
    head: str = ""
    blocked: tuple[dict, int] | None = None


def _audit_clone(request: AuditRequest, record: dict, *, output) -> _CloneAudit:
    """The three non-negotiable conditions on the clone."""
    clean = promote.clone_is_clean(request.clone)
    head = promote.clone_head(request.clone)
    linear = promote.history_is_linear(request.clone, request.base, head)
    commits, files_touched, added_paths = promote.collect_clone_facts(request.clone, request.base, head)
    coverage = (check_paths(request.expected_paths, files_touched) if isinstance(request, _DreamAuditRequest)
                else check_coverage(str(request.plan_record), files_touched, added_paths, request.archive_root))

    record["clone_head"] = head
    record["clone_clean"] = clean
    record["history_linear"] = linear
    record["commits"] = commits
    record["files_touched"] = files_touched
    record.update(coverage)

    blocked_reason = None
    if not clean:
        blocked_reason = "clone working tree not clean after the write pass"
    elif not linear:
        blocked_reason = "clone history is not a linear first-parent chain (merge commit found)"
    elif coverage["coverage_status"] != "clean":
        blocked_reason = f"coverage {coverage['coverage_status']}"

    if blocked_reason:
        blocked = _block(record, request, blocked_reason, EXIT_AUDIT_BLOCKED, output=output)
        return _CloneAudit(blocked=blocked)
    return _CloneAudit(head=head)


def _promote(request: AuditRequest, record: dict, head: str, *, output) -> tuple[dict, int] | None:
    """Fetch + fast-forward of the exact audited OID. None if promoted."""
    try:
        git(request.vault, "fetch", str(request.clone), request.branch)
        fetched_tip = git(request.vault, "rev-parse", "FETCH_HEAD").strip()
        if fetched_tip != head:
            raise GitCommandError(f"fetched tip {fetched_tip} does not match the audited OID {head}")
        git(request.vault, "merge-base", "--is-ancestor", request.base, fetched_tip)
        if isinstance(request, _DreamAuditRequest):
            if not _vault_matches(request):
                return _block(record, request, t("The Vault changed during Dreaming."), EXIT_STALE, output=output)
            if request.push_if_clean:
                record["pushed"] = promote.push_audited_tip(request.vault, request.branch, fetched_tip)
                if not _vault_matches(request):
                    return _block(record, request, t("The Vault changed during Dreaming."), EXIT_STALE, output=output)
        git(request.vault, "merge", "--ff-only", fetched_tip)
    except GitCommandError as exc:
        return _block(record, request, f"promotion failed: {exc}", EXIT_INTERNAL_OR_PUBLISH_FAILED, output=output)
    record["promoted"] = True
    record["promoted_oid"] = head
    return None


def _publish_if_requested(request: AuditRequest, record: dict, *, output) -> int:
    if not request.push_if_clean:
        return EXIT_OK
    if not request.engine_scripts:
        output("vault-groom: " + t("push_if_clean requires engine_scripts, skipping publish."))
        return EXIT_INTERNAL_OR_PUBLISH_FAILED
    try:
        proc = promote.run_publish(request.vault, request.engine_scripts)
    except (OSError, subprocess.TimeoutExpired) as exc:
        record["publish_error"] = type(exc).__name__
        return EXIT_INTERNAL_OR_PUBLISH_FAILED
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    if proc.returncode == 0:
        record["pushed"] = True
        return EXIT_OK
    record["publish_error"] = f"exit {proc.returncode}"
    output(
        "vault-groom: " + t("publish failed (agent_sync.py exited {returncode}) -- the promotion already "
                            "landed locally, inspect or revert by hand.",
                            returncode=proc.returncode)
    )
    return EXIT_INTERNAL_OR_PUBLISH_FAILED


def _record_in_backlog(request: AuditRequest, record: dict, *, output) -> tuple[str, str | None, tuple[dict, int] | None]:
    """Under the groom lock: appends the run's line to the backlog note and commits it.

    The promotion has already landed when this runs, so a failure here cannot undo it: it comes
    back as a block (None when it worked) instead of escaping, or the caller loses the record.
    """
    from nexgen_core.lock import HostLock, LockTimeoutError

    try:
        with HostLock(lock_path=request.state_dir / "groom.lock", timeout=30, command_name="vault-groom-promote"):
            line, appended = promote.append_backlog_line(request.vault, record)
            commit = promote.commit_backlog(request.vault, request.timestamp) if appended else None
        return line, commit, None
    except LockTimeoutError as exc:
        blocked = _block(record, request, f"could not acquire groom lock: {exc}", EXIT_INTERNAL_OR_PUBLISH_FAILED, output=output)
        return "", None, blocked
    except (OSError, GitCommandError) as exc:
        blocked = _block(
            record, request, f"the promotion landed but recording it failed: {exc}",
            EXIT_INTERNAL_OR_PUBLISH_FAILED, output=output,
        )
        return "", None, blocked


def _run_audit_impl(request: AuditRequest, *, output=print) -> tuple[dict, int]:
    """Implementazione interna del promotion gate (run_audit delega qui)."""
    record = _new_record(request)

    if request.write_exit_code != 0:
        return _block(
            record, request, f"the write-pass runner exited {request.write_exit_code}",
            EXIT_AUDIT_BLOCKED, output=output,
        )

    if not request.clone.is_dir():
        reason = f"expected clone directory is missing: {request.clone}"
        record["blocked_reason"] = reason
        output(f"vault-groom: {reason}")
        return record, EXIT_INTERNAL_OR_PUBLISH_FAILED

    audited = _audit_clone(request, record, output=output)
    if audited.blocked is not None:
        return audited.blocked
    head = audited.head

    blocked = _check_freshness(request, record, output=output)
    if blocked is not None:
        return blocked

    if isinstance(request, _DreamAuditRequest):
        return _promote_with_backlog(request, record, output=output)

    blocked = _promote(request, record, head, output=output)
    if blocked is not None:
        return blocked

    line, backlog_commit, blocked = _record_in_backlog(request, record, output=output)
    if blocked is not None:
        return blocked

    exit_code = _publish_if_requested(request, record, output=output)
    promote.remove_promoted_clone(request.clone)

    output(t("promoted OID: {head}", head=head))
    output(t("backlog line: {value}", value=line.rstrip()))
    output(t("backlog commit: {value}", value=backlog_commit or '(nothing to commit)'))
    output(f"pushed: {str(record['pushed']).lower()}")

    return record, exit_code


def _check_freshness(request: AuditRequest, record: dict, *, output) -> tuple[dict, int] | None:
    """Keep the clone for inspection when the Vault no longer matches its audited base."""
    try:
        real_head = promote.clone_head(request.vault)
    except GitCommandError as exc:
        return _block(record, request, f"could not read the real vault's HEAD: {exc}",
                      EXIT_INTERNAL_OR_PUBLISH_FAILED, output=output)
    record["vault_head_at_audit"] = real_head
    if real_head == request.base:
        return None
    reason = (t("The Vault changed during Dreaming.") if isinstance(request, _DreamAuditRequest)
              else "vault moved during grooming")
    record["blocked_reason"] = reason
    promote.write_quarantine_marker(request.clone, reason, request.timestamp)
    if isinstance(request, _DreamAuditRequest):
        output(reason)
    else:
        output(
            "vault-groom: " + t("{reason} (expected HEAD {base}, found {real_head}) -- nothing promoted, vault "
                                "untouched. Clone kept for inspection at {clone}",
                                reason=reason, base=request.base, real_head=real_head, clone=request.clone)
        )
    return record, EXIT_STALE


def _vault_matches(request: AuditRequest) -> bool:
    """Check the same branch, commit and clean tree immediately before promotion."""
    return (git(request.vault, "rev-parse", "--abbrev-ref", "HEAD").strip() == request.branch
            and promote.clone_head(request.vault) == request.base
            and promote.clone_is_clean(request.vault))


def _promote_with_backlog(request: AuditRequest, record: dict, *, output) -> tuple[dict, int]:
    """Prepare the Dreaming register in the clone, then fast-forward both changes together."""
    try:
        _line, appended = promote.append_backlog_line(request.clone, record)
        record["backlog_commit"] = promote.commit_backlog(request.clone, request.timestamp) if appended else None
        head = promote.clone_head(request.clone)
        if not _backlog_commit_matches(request, record["clone_head"], head, appended):
            return _block(record, request, t("The Dreaming register changed outside its planned commit."),
                          EXIT_AUDIT_BLOCKED, output=output)
    except (OSError, GitCommandError, ValueError) as exc:
        return _block(record, request, f"could not record Dreaming: {exc}",
                      EXIT_INTERNAL_OR_PUBLISH_FAILED, output=output)
    try:
        with host_mutation("vault dream promote", state_dir=request.state_dir.parent, timeout=30):
            blocked = _promote(request, record, head, output=output)
    except LockTimeoutError as exc:
        return _block(record, request, str(exc), EXIT_INTERNAL_OR_PUBLISH_FAILED, output=output)
    if blocked is not None:
        return blocked
    promote.remove_promoted_clone(request.clone)
    return record, EXIT_OK


def _backlog_commit_matches(request: AuditRequest, prior: str, head: str, appended: bool) -> bool:
    """Audit the final register commit too, before its OID can travel to the Vault."""
    commits, paths, _added = promote.collect_clone_facts(request.clone, prior, head)
    return (len(commits) == int(appended)
            and paths == ([BACKLOG_NOTE] if appended else [])
            and promote.clone_is_clean(request.clone)
            and promote.history_is_linear(request.clone, request.base, head))


def run_audit(request: AuditRequest, *, output=print) -> tuple[dict, int]:
    """The promotion gate. Returns (record, exit_code); it doesn't write
    the JSON record to disk itself -- that's the caller's job (CLI or
    groom.py), which knows where to put it."""
    return _run_audit_impl(request, output=output)
