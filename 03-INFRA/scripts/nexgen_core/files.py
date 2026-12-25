"""One way to write files: atomic renames, timestamped backups, one policy.

Writing a config is the most failure-sensitive thing this engine does --
a truncated file is a CLI that no longer starts -- and the mechanics used
to live in four places with subtly different semantics: the scheduler's
writer preserved file modes and retried Windows antivirus locks, the
renderer's rotated the last three backups, everyone else accumulated.
Any fix to one copy (a retry, a permission bit) silently missed the other
three. This module is the single implementation; every writer delegates
to it, keeping only its own naming/retention choice as parameters.
"""
from __future__ import annotations

import contextlib
import os
import random
import re
import tempfile
import time
from pathlib import Path

from nexgen_core import file_modes
from nexgen_core.i18n import t
from nexgen_core.processes import no_window_kwargs

#: How many backups of one file survive an ordinary write. The renderer and the
#: scheduler already pass it; making it the default is what stops every other
#: writer from leaving one more copy per cycle behind.
DEFAULT_BACKUP_KEEP = 3

#: The names this engine generates for its own backups, and nothing else: the
#: timestamp of `_backup_file_impl` (with or without the `pre-<tag>` prefix), the
#: materializer's `<name>.bak-<stamp>` and the third-party bump's `-<n>` collision
#: suffix. The stamp and the sequence are captured so rotation orders by when the
#: copy was made, not by the tag its name happens to start with. A copy a person
#: named by hand never matches.
_ENGINE_BACKUP = re.compile(
    r"^\.bak-(\d{8}-\d{6})(?:-(\d+)(?:-[a-z0-9_]+)?)?(?:\.bak)?$"
    r"|^\.pre-[A-Za-z0-9_.-]+?-(\d{8}-\d{6})(?:-(\d+)(?:-[a-z0-9_]+)?)?\.bak$"
)

#: Retry budget per filesystem operation. Locks from antivirus/indexing
#: usually clear in milliseconds, but a scan of a fresh file on a loaded
#: Windows box can hold it longer; past this budget the error is real and
#: must surface, not be retried forever. A directory swap (a provisioned
#: workspace, a skill cache) waits behind the same lock.
_RETRY_BUDGET_SECONDS = 2.0

#: What Windows says while another process holds the handle for a moment:
#: access denied (5), sharing violation (32), lock violation (33). Python
#: maps all three onto PermissionError, and a denial raised by a test or by
#: an exotic filesystem carries no winerror at all: that is still the same
#: "somebody has it open" case, never a policy that will never change.
_TRANSIENT_LOCK_WINERRORS = frozenset({5, 32, 33})


def _is_transient_lock(exc: OSError) -> bool:
    """A denial that clears by itself, as opposed to a permission that never will."""
    winerror = getattr(exc, "winerror", None)
    return winerror is None or winerror in _TRANSIENT_LOCK_WINERRORS


def retry_transient_lock(operation):
    """Retry a transient file lock, never conceal a persistent denial.

    One implementation for every path move as well as every write: a rename
    of a freshly written directory failed the whole operation while an
    antivirus scan or a just-exited child still held it open, and the fix
    belonged to the move (provision's workspace swap, a skill cache bump),
    not only to the byte writers.

    The wait is jittered: writers that collided on one target (Windows denies
    a replace while another is in flight) would otherwise retry in lockstep
    and collide again until the budget ran out. And it stays short: among many
    writers the target is free only in brief gaps, and a wait that grew to
    hundreds of milliseconds left a dozen tries, all of which could miss.
    """
    deadline = time.monotonic() + _RETRY_BUDGET_SECONDS
    delay = 0.005
    while True:
        try:
            return operation()
        except PermissionError as exc:
            if not _is_transient_lock(exc):
                raise
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise
            time.sleep(min(delay * random.uniform(0.5, 1.5), remaining))
            delay = min(delay * 2, 0.05)


def atomic_write_text(
    path: Path, text: str, *, preserve_mode: bool = True, exclusive: bool = False, newline: str | None = None
) -> None:
    """Write-then-rename: a crash mid-write never leaves a truncated file.

    Carries the permission bits across the rename (a config rewritten
    without its `0600` would silently widen who can read secrets; setuid /
    setgid / sticky bits are never carried: they describe execution, not
    readability, and inheriting them from a compromised source would
    escalate it) and retries transient `PermissionError`s (Windows locks
    from antivirus/indexing), which was previously only the scheduler's
    writer behavior.

    The complete temporary file is fsynced before publication; directory
    fsync is best-effort where the filesystem supports it. Exclusive
    creation publishes with a hard link and refuses an existing target.
    The temp name is unique per process, thread and call (never just the
    PID): two writers in one process, or a stale tmp from a crashed run,
    cannot silently clobber each other.
    """
    _atomic_publish(path, text, binary=False, preserve_mode=preserve_mode, exclusive=exclusive, newline=newline)


def atomic_write_bytes(path: Path, data: bytes, *, preserve_mode: bool = True) -> None:
    """`atomic_write_text` for content that must reach the disk byte for byte (a script, a binary)."""
    _atomic_publish(path, data, binary=True, preserve_mode=preserve_mode, exclusive=False, newline=None)


def _atomic_publish(
    path: Path, payload: str | bytes, *, binary: bool, preserve_mode: bool, exclusive: bool, newline: str | None
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    old_mode = None
    if preserve_mode:
        try:
            old_mode = retry_transient_lock(path.stat).st_mode & 0o777
        except FileNotFoundError:
            pass
    # mkstemp creates an exclusive, private file. Only this call's temporary
    # file belongs to us; a filename glob cannot establish ownership.
    fd, name = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(name)
    try:
        opened = os.fdopen(fd, "wb") if binary else os.fdopen(fd, "w", encoding="utf-8", newline=newline)
        with opened as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        # Windows refuses to replace a read-only file and refuses to delete one:
        # the write bit is cleared for the swap and the original mode is put
        # back on the published file, so nothing read-only stays read-only by
        # accident (the temporary stays writable until it is gone).
        if old_mode is not None and not old_mode & 0o200:
            retry_transient_lock(lambda: os.chmod(path, old_mode | 0o200))
        retry_transient_lock(lambda: os.link(tmp, path) if exclusive else os.replace(tmp, path))
        if old_mode is not None:
            retry_transient_lock(lambda: os.chmod(path, old_mode))
        # Some filesystems (and Windows) do not support directory fsync.
        with contextlib.suppress(OSError):
            dir_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
    finally:
        retry_transient_lock(lambda: tmp.unlink(missing_ok=True))


def publish_symlink(link: Path, target: Path) -> None:
    """Make `link` point at `target` without ever leaving it missing.

    The link is built under a unique name beside the destination and renamed
    over it, so a failure (no symlink privilege on Windows, a full disk)
    leaves whatever was at `link` exactly as it was. Unlinking first and
    linking afterwards left a window with nothing there, and no way back
    when the second step failed. Raises OSError; the caller decides the
    fallback (a copy).
    """
    link = Path(link)
    link.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f"{link.name}.", suffix=".lnk", dir=link.parent)
    os.close(fd)
    tmp = Path(name)
    tmp.unlink()
    try:
        tmp.symlink_to(target)
        retry_transient_lock(lambda: os.replace(tmp, link))
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)


def secure_artifact(directory: Path, path: Path | None = None) -> None:
    """Establish privacy before writing: 0700 directory, 0600 file on POSIX.

    Permission failures surface. Windows uses the profile's inherited ACL;
    POSIX chmod cannot establish a Windows access-control policy.
    """
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        os.chmod(directory, 0o700)
        if path is not None:
            os.chmod(path, 0o600)


def write_private_text(path: Path, text: str, *, exclusive: bool = False) -> None:
    """Publish complete private bytes, optionally refusing an ID collision."""
    secure_artifact(path.parent)
    atomic_write_text(path, text, preserve_mode=False, exclusive=exclusive)


def symlink_write_target(path: Path, keep: Path) -> Path:
    """The file to write so an existing symlink survives the write.

    A dotfiles-managed config is a link into its repository: replacing the link
    detaches the file from where its owner keeps it, so the resolved file is
    written instead. A link to `keep` itself is the exception: writing through
    it would modify the source, so the link is the one to replace.
    """
    if not path.is_symlink():
        return path
    try:
        resolved = path.resolve()
    except RuntimeError:  # symlink loop: there is no target to write through
        return path
    return path if resolved == keep.resolve() else resolved


def _safe_tag(tag: str | None) -> str | None:
    """A tag that cannot escape the backup filename or its rotation glob."""
    if tag is None:
        return None
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", tag).strip(".-")
    return cleaned or "untagged"


def _is_clean_vs_head(path: Path) -> bool:
    """True only when git proves the file is tracked AND unmodified vs HEAD.

    Every failure mode (no git binary, outside a repo, no commits yet,
    git error, timeout) returns False: a missed backup is unrecoverable,
    a redundant one is just disk debris. Note `git diff --quiet` alone is
    NOT proof -- it exits 0 for untracked files too -- so tracked-ness is
    checked separately with `ls-files --error-unmatch`.
    """
    import shutil
    import subprocess

    if shutil.which("git") is None:
        return False
    try:
        anchor = path if path.is_dir() else path.parent
        top = subprocess.run(
            ["git", "-C", str(anchor), "rev-parse", "--show-toplevel"],
            capture_output=True, stdin=subprocess.DEVNULL,
            # A localized git message is not guaranteed to be valid UTF-8, and
            # the strict decode raised (in subprocess's own reader thread) with
            # the output replaced by nothing: the call then failed on a None
            # instead of taking the backup it was deciding about.
            encoding="utf-8", errors="replace", timeout=15,
            **no_window_kwargs(),
        )
        if top.returncode != 0:
            return False
        rel = os.path.relpath(path, top.stdout.strip())
        if rel.startswith(".."):
            return False
        root = top.stdout.strip()
        tracked = subprocess.run(
            ["git", "-C", root, "ls-files", "--error-unmatch", "--", rel],
            capture_output=True, stdin=subprocess.DEVNULL, timeout=15,
            **no_window_kwargs(),
        )
        if tracked.returncode != 0:
            return False
        clean = subprocess.run(
            ["git", "-C", root, "diff", "--quiet", "HEAD", "--", rel],
            capture_output=True, stdin=subprocess.DEVNULL, timeout=15,
            **no_window_kwargs(),
        )
        return clean.returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _backup_file_impl(path: Path, *, tag: str | None = None, keep: int | None = DEFAULT_BACKUP_KEEP,
                       text: str | None = None, skip_if_committed: bool = False) -> Path | None:
    """Timestamped copy of an EXISTING file, made BEFORE any write.

    Every incident that justified this package started with a config file
    overwritten with nothing to recover from. No backup for a file that
    doesn't exist yet -- there's nothing to preserve.

    `tag` names the reason (`permissions`, `instructions`, ...), producing
    `<name>.pre-<tag>-<timestamp>.bak`; without it, `<name>.bak-<timestamp>`.
    An exclusive filename keeps simultaneous backups distinct. `keep`
    rotates: only that many newest engine backups of the same file survive,
    whatever their tag; the default is three. ``None`` keeps every copy.
    ``text`` snapshots bytes already read by a caller instead of rereading
    a live file that may have changed; that snapshot is published privately.
    ``skip_if_committed`` skips the backup when git proves the on-disk
    content is already committed (tracked and clean vs HEAD): the previous
    version is recoverable with `git show HEAD:<path>` on any machine, so a
    local copy only adds debris. Any doubt (untracked, dirty, no repo, git
    missing or failing) still takes the backup. Returns None when skipped,
    same as for a file that doesn't exist yet.
    """
    import shutil

    path = Path(path)
    if text is None and not path.is_file():
        return None
    file_modes.remember(path)  # every engine write of a person's file passes here first
    if skip_if_committed and text is None and _is_clean_vs_head(path):
        return None
    stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns()}"
    safe = _safe_tag(tag)
    stem = f"{path.name}.pre-{safe}-{stamp}" if safe else f"{path.name}.bak-{stamp}"
    fd, name = tempfile.mkstemp(prefix=stem + "-", suffix=".bak", dir=path.parent)
    os.close(fd)
    backup_path = Path(name)
    try:
        if text is None:
            shutil.copy2(path, backup_path)
            # copy2 gives the backup the source's mode, which undoes the
            # private mkstemp file made above. Rendered configs hold bearer
            # tokens, so a backup must never be readable by more people than
            # the mkstemp default allows.
            if os.name != "nt":
                os.chmod(backup_path, 0o600)
        else:
            atomic_write_text(backup_path, text, preserve_mode=False)
    except BaseException:
        backup_path.unlink(missing_ok=True)
        raise
    if keep is not None:
        _prune_backups(path, keep, backup_path)
    return backup_path


def backup_file(path: Path, *, tag: str | None = None, keep: int | None = DEFAULT_BACKUP_KEEP,
                text: str | None = None, skip_if_committed: bool = False) -> Path | None:
    """Delega a :func:`_backup_file_impl`; firma e comportamento invariati."""
    return _backup_file_impl(path, tag=tag, keep=keep, text=text, skip_if_committed=skip_if_committed)


def _prune_backups(path: Path, keep: int, made: Path | None = None) -> None:
    """Drops rotated-out backups, oldest first. Runs only after the new
    content is safely on disk: pruning before a write that then fails
    would delete history and deliver nothing.

    The count is per file, not per tag: a config written for two reasons does
    not keep three copies of each. Only :data:`_ENGINE_BACKUP` names are
    candidates, and they are ordered by the stamp in the name (a `copy2` backup
    carries the source's mtime, so the filesystem cannot answer this); a copy
    the person named by hand is never deleted here. `made`, the copy this call just made, never goes:
    Windows' clock can give two copies one number, and then only their random part orders them.
    """
    found = []
    for candidate in path.parent.iterdir():
        if not candidate.name.startswith(path.name):
            continue
        match = _ENGINE_BACKUP.match(candidate.name[len(path.name):])
        if match:
            found.append((match.group(1) or match.group(3), int(match.group(2) or match.group(4) or 0),
                          candidate.name, candidate))
    older = [old for *_, old in sorted(found) if old != made]
    for old in older[: max(len(found) - keep, 0)]:
        old.unlink(missing_ok=True)


def prune_backups(path: Path, keep: int = 0) -> None:
    """Drops this engine's backups of `path` beyond `keep`; hand-named copies stay."""
    _prune_backups(Path(path), keep)


def _write_text_if_changed_impl(
    path: Path, text: str, *, tag: str | None = None, keep: int | None = None,
    skip_if_committed: bool = False,
) -> bool:
    """Backup (policy as in :func:`backup_file`) and atomic-write, but only
    when the content actually differs.

    The guard cycle runs twice an hour: rewriting a byte-identical file
    every cycle changes mtimes and piles up backups for nothing. Returns
    True when it wrote.
    """
    path = Path(path)
    # Editing a file means editing the file a symlink points to. Replacing the
    # link itself silently detached a dotfiles-managed config (~/.bashrc into a
    # dotfiles repository) from the place its owner keeps it. The backup stays
    # beside the link, so it never lands inside someone's dotfiles repository.
    try:
        target = path.resolve() if path.is_symlink() else path
    except RuntimeError as exc:  # symlink loop
        raise OSError(t("Refusing to write through a symlink loop at {path}", path=path)) from exc
    # Text that carries its own CRLF (a VBS wrapper) is read and written untranslated:
    # translating made Windows write `\r\r\n`, so it never compared equal and every
    # cycle rewrote it and left one more backup.
    newline = "" if "\r\n" in text else None
    if target.is_file():
        try:
            with target.open(encoding="utf-8", newline=newline) as handle:
                current = handle.read()
            if current == text:
                return False
        except UnicodeDecodeError as exc:
            # The file exists but cannot be read as text: overwriting it
            # would destroy content nobody inspected. Fail closed instead
            # of publishing new bytes over an unknown original.
            raise OSError(t("Refusing to overwrite unreadable file {path}: {exc}", path=path, exc=exc)) from exc
        except OSError:
            # Unreadable for permissions: the write below would fail too,
            # but with the original already backed up. Let it surface there.
            pass
    # The clean-vs-HEAD proof must be taken on the file that is written
    # (`target`), not on the link: a committed link is "clean" even while the
    # real file it points to has uncommitted edits.
    made = None
    if not (skip_if_committed and _is_clean_vs_head(target)):
        made = backup_file(path, tag=tag)
    atomic_write_text(target, text, newline=newline)
    if keep is not None:
        _prune_backups(path, keep, made)
    return True


def write_text_if_changed(
    path: Path, text: str, *, tag: str | None = None, keep: int | None = None,
    skip_if_committed: bool = False,
) -> bool:
    """Delega a :func:`_write_text_if_changed_impl`; firma e comportamento invariati."""
    return _write_text_if_changed_impl(path, text, tag=tag, keep=keep, skip_if_committed=skip_if_committed)
