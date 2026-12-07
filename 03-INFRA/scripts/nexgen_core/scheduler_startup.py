"""The Windows logon fallback that keeps the guard running without Task Scheduler.

One job: publish the generated wrapper into the Startup folder when `schtasks.exe`
refuses the logon trigger, rotating the previous copy out of the folder Windows
executes at logon. It lives beside the scheduler because that file is past its
size ceiling, and because this is the one part of it that a machine without Task
Scheduler exercises on its own.
"""
from __future__ import annotations

from pathlib import Path

#: How many previous Startup fallback scripts survive rotation.
STARTUP_FALLBACK_KEEP = 3


def _startup_backup_dir(startup_vbs: Path) -> Path:
    """Sibling of the Startup folder: Windows never executes it."""
    return startup_vbs.parent.parent / "NeXgen-Backup"


def _remove_stray_startup_backups(startup_vbs: Path) -> None:
    """Drops previous-version backups from inside the Startup folder.

    Every file in there runs at logon, including `.bak` copies, so
    anything matching our backup stem is a stray and goes away.
    Best-effort: a locked file is retried on the next cycle.
    """
    for stray in sorted(startup_vbs.parent.glob(startup_vbs.name + "*.bak")):
        try:
            stray.unlink()
        except OSError:  # nexgen: allow reason="a locked stray backup is retried on the next cycle; the logon fallback is still published"
            pass


def startup_script(startup_dir: Path) -> Path:
    """The one file this engine may put in the Startup folder of `startup_dir` (APPDATA)."""
    return startup_dir / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "KnowledgeVault Agent Sync.vbs"


def is_engine_startup_script(path: Path) -> bool:
    """True for the guard wrapper this engine wrote, recognised by what it runs."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:  # nexgen: allow reason="a file that cannot be read cannot be proved ours: it stays"
        return False
    return 'processEnv("AGENT_ENGINE_ROOT")' in text and '& " guard"' in text


def remove_startup_fallback(startup_dir: Path, log) -> None:
    """Takes the Startup copy away once the logon task starts the guard: one start per sign-in.

    The copies earlier versions left in that folder go too: Windows opens every file there.
    """
    startup_vbs = startup_script(startup_dir)
    if not startup_vbs.parent.is_dir():
        return
    _remove_stray_startup_backups(startup_vbs)
    if not is_engine_startup_script(startup_vbs):
        return
    try:
        startup_vbs.unlink()
    except OSError as exc:  # nexgen: allow reason="a script held open is retried on the next cycle and never blocks the install"
        log(f"startup: cannot remove the duplicate logon script ({type(exc).__name__})")
        return
    log("startup: removed the duplicate logon script; the logon task starts the guard")


def _install_startup_fallback(startup_dir: Path, content: str, heartbeat_ok: bool, log) -> bool:
    """Publishes the Startup-folder logon fallback, rotating its backups.

    Writes only when the content changed; keeps the newest
    STARTUP_FALLBACK_KEEP previous scripts in a sibling directory
    Windows never executes, so a version flap mid-update cannot leave
    runnable `.bak` copies behind in the Startup folder.
    """
    from nexgen_core.files import atomic_write_bytes, atomic_write_text, backup_file
    startup_vbs = startup_script(startup_dir)
    backup_dir = _startup_backup_dir(startup_vbs)
    startup_vbs.parent.mkdir(parents=True, exist_ok=True)
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        _remove_stray_startup_backups(startup_vbs)
        if startup_vbs.exists() or startup_vbs.is_symlink():
            existing = startup_vbs.read_bytes()
            if existing == content.encode("utf-8"):
                return heartbeat_ok
            # The copy is made from a twin in the backup folder: no backup ever exists,
            # not even for an instant, in the folder Windows opens at sign-in.
            twin = backup_dir / startup_vbs.name
            atomic_write_bytes(twin, existing)
            try:
                kept = backup_file(twin, tag="startup", keep=STARTUP_FALLBACK_KEEP)
            finally:
                twin.unlink(missing_ok=True)
            log(f"startup: kept previous logon script as {kept}")
        atomic_write_text(startup_vbs, content, newline="")
    except OSError as exc:
        log(f"startup: cannot safely publish fallback ({type(exc).__name__}); previous script preserved")
        return heartbeat_ok
    log(f"startup: fallback logon installed {startup_vbs}")
    return heartbeat_ok
