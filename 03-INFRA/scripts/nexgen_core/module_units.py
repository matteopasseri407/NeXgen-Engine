"""User systemd unit installation and removal for declared modules.

Split out of ``module_install.py`` so unit rendering, enabling, re-enabling,
and stopping live in short focused steps; ``module_install.py`` re-exports
``install_systemd_units`` and ``_write_if_different``.
"""
from __future__ import annotations

import shutil
import sys
from collections.abc import Callable
from pathlib import Path

from nexgen_core.module_requirements import _run
from nexgen_core.modules import ModuleDef
from nexgen_core.scheduler import host_mutations_disabled
from nexgen_core.i18n import t


def _write_if_different(path: Path, content: str, dry_run: bool) -> bool:
    """True when it wrote. Idempotence is what lets the guard call this often."""
    if path.is_file() and path.read_text(encoding="utf-8") == content:
        return False
    if dry_run:
        return True
    from nexgen_core.files import atomic_write_text

    atomic_write_text(path, content)
    return True


def _write_unit_files(
    module: ModuleDef,
    source: Path,
    unit_dir: Path,
    dry_run: bool,
    actions: list[str],
) -> list[str]:
    """Copy declared unit files when their contents changed. Returns changed unit names."""
    changed: list[str] = []
    for rel in module.provides.systemd_units:
        src = source / rel
        if not src.is_file():
            actions.append(t("{id}: unit {rel} missing from {source}", id=module.id, rel=rel, source=source))
            continue
        dst = unit_dir / src.name
        try:
            if _write_if_different(dst, src.read_text(encoding="utf-8"), dry_run):
                changed.append(src.name)
                actions.append(f"{module.id}: unit {src.name} installed")
        except UnicodeDecodeError as exc:
            actions.append(t("{id}: unit {rel} is not text ({exc}); skipped", id=module.id, rel=rel, exc=exc))
            continue
    return changed


def _enable_changed_units(
    module: ModuleDef,
    systemctl: str,
    changed: list[str],
    actions: list[str],
) -> None:
    """Reload systemd user daemon and enable newly installed or updated units."""
    _run([systemctl, "--user", "daemon-reload"])
    # Enabled, not started: bringing a module up is the user's move, and a
    # unit that needs a GPU must not race the machine's own startup.
    result = _run([systemctl, "--user", "enable", *changed])
    if result is not None and result.returncode != 0:
        actions.append(t("{id}: enabling units failed: {value}",
                         id=module.id, value=(result.stderr or result.stdout).strip()))


def _reenable_disabled_units(
    module: ModuleDef,
    systemctl: str,
    unit_dir: Path,
    actions: list[str],
) -> None:
    """Repair unit drift by re-enabling units whose files exist but were disabled."""
    # Files unchanged but a unit may have been disabled by hand: a disabled
    # unit is drift like any other, so re-enable what is not enabled.
    names = [
        Path(rel).name for rel in module.provides.systemd_units
        if (unit_dir / Path(rel).name).is_file()
    ]
    if not names:
        return
    check = _run([systemctl, "--user", "is-enabled", *names])
    if check is None or check.returncode not in (0, 1):
        # returncode 1 just means "some unit is disabled"; anything else
        # (no bus, no systemd) is not a state we can repair from here.
        return
    states = check.stdout.splitlines()
    to_enable = [
        name for name, state in zip(names, states)
        if state.strip() not in ("enabled", "enabled-runtime")
    ]
    if not to_enable:
        return
    _run([systemctl, "--user", "daemon-reload"])
    result = _run([systemctl, "--user", "enable", *to_enable])
    if result is not None and result.returncode == 0:
        actions.append(t("{id}: re-enabled disabled unit(s): {value}", id=module.id, value=', '.join(to_enable)))
    else:
        detail = (result.stderr or result.stdout).strip() if result else "systemctl unreachable"
        actions.append(t("{id}: re-enabling units failed ({detail})", id=module.id, detail=detail))


def install_systemd_units(
    module: ModuleDef,
    home: Path,
    dry_run: bool = False,
    log: Callable[[str], None] = lambda _msg: None,
) -> list[str]:
    """Copy and enable the module's user units, without touching the engine's.

    Returns only what CHANGED. A note about the platform is reported through
    ``log``: keeping it among the actions would make every guard cycle look
    like a modification, and idempotence would be a claim rather than a fact.
    """
    actions: list[str] = []
    if not module.provides.systemd_units:
        return actions
    if not sys.platform.startswith("linux"):
        # Saying nothing here would leave the module looking installed on a
        # platform where half of it cannot exist.
        log(
            f"{module.id}: {len(module.provides.systemd_units)} systemd unit(s) declared, "
            f"but this is {sys.platform}: they were not installed"
        )
        return actions
    source = module.source_path
    if source is None:
        actions.append(t("{id}: declares systemd units but no 'source' to read them from", id=module.id))
        return actions

    unit_dir = home / ".config" / "systemd" / "user"
    changed = _write_unit_files(module, source, unit_dir, dry_run, actions)

    if dry_run or host_mutations_disabled():
        return actions
    systemctl = shutil.which("systemctl")
    if not systemctl:
        if changed:
            actions.append(t("{id}: systemctl not found; units written but not enabled", id=module.id))
        return actions
    if changed:
        _enable_changed_units(module, systemctl, changed, actions)
        return actions
    # (changed non-empty returns above; this path is files-intact.)
    _reenable_disabled_units(module, systemctl, unit_dir, actions)
    return actions


def uninstall_systemd_units(
    module: ModuleDef,
    home_dir: Path,
    dry_run: bool,
    actions: list[str],
) -> bool:
    """Stop, disable, and remove the module's user units. False if stop/disable failed."""
    units = [Path(rel).name for rel in module.provides.systemd_units]
    present = [u for u in units if (home_dir / ".config" / "systemd" / "user" / u).is_file()]
    if present and not dry_run and not host_mutations_disabled():
        systemctl = shutil.which("systemctl")
        if systemctl:
            # Stopped as well as disabled: a unit left running after its module
            # was removed is the kind of orphan nobody thinks to look for.
            # A failed stop/disable is reported, not ignored: unlinking the
            # files under a still-running orphan hides it instead of removing it.
            stopped = _run([systemctl, "--user", "disable", "--now", *present])
            if stopped is None or stopped.returncode != 0:
                actions.append(
                    t("{id}: unit stop/disable failed, files kept in place until the units actually stop "
                      "(check `systemctl --user status {present}`)",
                      id=module.id, present=present[0])
                )
                return False
    for unit in present:
        path = home_dir / ".config" / "systemd" / "user" / unit
        if not dry_run:
            path.unlink(missing_ok=True)
        actions.append(f"{module.id}: unit {unit} removed")
    if present and not dry_run and not host_mutations_disabled():
        systemctl = shutil.which("systemctl")
        if systemctl:
            _run([systemctl, "--user", "daemon-reload"])
    return True
