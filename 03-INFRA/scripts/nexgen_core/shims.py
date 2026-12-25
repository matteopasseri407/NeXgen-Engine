"""Launcher generator, from a single description for both platforms.

There's one real command, `nexgen`. Every other name is a legacy alias: we
still generate them because an already-installed machine invokes them by
path, and because the upgrade to the new version is run by the OLD
`nexgen-update`. Breaking the name tree means leaving three machines with
half-working commands.

An alias isn't a copy of the logic: it's `nexgen` with some verbs already in front.
"""
from __future__ import annotations

import stat
import sys
from pathlib import Path

from nexgen_core import updater_rescue
from nexgen_core.files import atomic_write_text
from nexgen_core.paths import installed_as_package, resolve_home, resolve_runtime_dir, resolve_state_dir
from nexgen_core.processes import launcher_path

#: The real command.
PRIMARY = "nexgen"

#: The legacy names, with the verbs each one prepends. An empty list means
#: "pass the arguments through as-is": `agent-sync doctor -v` becomes
#: `nexgen doctor -v` with no translation.
LEGACY_ALIASES: dict[str, list[str]] = {
    "agent-sync": [],
    "agent-doctor": ["doctor"],
    "vault-push": ["vault", "push"],
    "vault-groom": ["vault", "groom"],
    "vault-map": ["vault", "map"],
    "agent-now": ["tool", "now"],
    "agent-open-folder": ["tool", "open"],
    "nexgen-update": ["update"],
    "skills-sync": ["skill"],
    "agent-skill": ["skill"],
    "nexgen-local": ["local"],
    "nexgen-secrets": ["secrets-legacy"],
}

#: Names a person's Vault may have a launcher for already (its own tool): a file there that is not ours stays.
PERSONAL_NAMES = frozenset({"nexgen-secrets"})

#: What every launcher this module writes says in its header, on both platforms.
#: A retired launcher is recognised by this and by nothing else.
GENERATED_HEADER = "auto-generated, do not edit by hand"

_POSIX_TEMPLATE = """#!/usr/bin/env sh
# NeXgen Engine — auto-generated, do not edit by hand.
# {note}
NEXGEN_ENTRY="{entry}"
if [ -n "${{AGENT_ENGINE_ROOT:-}}" ] && [ -f "$AGENT_ENGINE_ROOT/scripts/nexgen_core/cli/__init__.py" ]; then
    NEXGEN_ENTRY="$AGENT_ENGINE_ROOT/scripts/nexgen_core/cli/__init__.py"
fi
# The engine that runs is the engine every command resolves: a clone outside
# ~/.nexgen-engine (the README's ~/KnowledgeVault) is not a missing engine.
AGENT_ENGINE_ROOT="${{NEXGEN_ENTRY%/scripts/nexgen_core/cli/__init__.py}}"
export AGENT_ENGINE_ROOT
# An update cut off while it replaced the program left a whole copy of it, which repairs the folder first.
if [ -f "{rescue}" ]; then NEXGEN_ENTRY="{rescue}"; fi
# The engine's own environment, once the guard has provisioned and verified it: it
# holds the libraries the local lane and the MCP servers need. A plain
# file test decides, so no interpreter is started just to choose one. Until then (or
# if it is gone) any suitable Python runs, which is all the guard and doctor need.
NEXGEN_RUNTIME="{runtime}"
if [ -f "$NEXGEN_RUNTIME/.provisioned" ] && [ -x "$NEXGEN_RUNTIME/bin/python" ]; then
    exec "$NEXGEN_RUNTIME/bin/python" "$NEXGEN_ENTRY" {prefix}"$@"
fi
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
        if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
            exec "$candidate" "$NEXGEN_ENTRY" {prefix}"$@"
        fi
    fi
done
echo "NeXgen: Python 3.11 or newer is required but was not found on PATH (tried python3, python)." >&2
echo "NeXgen: install Python 3.11+ and rerun the command." >&2
exit 1
"""

_WINDOWS_TEMPLATE = """@echo off
rem NeXgen Engine — auto-generated, do not edit by hand.
rem {note}
setlocal
set "NEXGEN_ENTRY={entry}"
if defined AGENT_ENGINE_ROOT (
    if exist "%AGENT_ENGINE_ROOT%\\scripts\\nexgen_core\\cli\\__init__.py" set "NEXGEN_ENTRY=%AGENT_ENGINE_ROOT%\\scripts\\nexgen_core\\cli\\__init__.py"
)
rem The engine that runs is the engine every command resolves (see the POSIX launcher).
for %%I in ("%NEXGEN_ENTRY%\\..\\..\\..\\..") do set "AGENT_ENGINE_ROOT=%%~fI"
rem An update cut off while it replaced the program left a whole copy of it, which repairs the folder first.
if exist "{rescue}" set "NEXGEN_ENTRY={rescue}"
rem The engine's own environment, once provisioned and verified (see the POSIX launcher).
set "NEXGEN_RUNTIME={runtime}"
if exist "%NEXGEN_RUNTIME%\\.provisioned" if exist "%NEXGEN_RUNTIME%\\Scripts\\python.exe" (
    "%NEXGEN_RUNTIME%\\Scripts\\python.exe" "%NEXGEN_ENTRY%" {prefix}%*
    rem 'nexgen uninstall' deletes this file while it runs: end without reading it again, keeping the code.
    (goto) 2>nul & call cmd /d /c exit /b %%errorlevel%%
)
where python >nul 2>&1
if %ERRORLEVEL% equ 0 (
    python -c "import sys; sys.exit(0 if sys.version_info>=(3,11) else 1)" >nul 2>&1 && (
        python "%NEXGEN_ENTRY%" {prefix}%*
        (goto) 2>nul & call cmd /d /c exit /b %%errorlevel%%
    )
)
where py >nul 2>&1
if %ERRORLEVEL% equ 0 (
    py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,11) else 1)" >nul 2>&1 && (
        py -3 "%NEXGEN_ENTRY%" {prefix}%*
        (goto) 2>nul & call cmd /d /c exit /b %%errorlevel%%
    )
)
echo NeXgen: Python 3.11 or newer is required but was not found on PATH. >&2
echo NeXgen: install Python 3.11+ and rerun the command. >&2
exit /b 1
rem The label marks a launcher of this form (checks/windows_forms.py).
:nexgen_done
exit /b %ERRORLEVEL%
"""


def ensure_executable(path: Path) -> None:
    """Sets the executable bit on POSIX systems."""
    if sys.platform != "win32" and path.exists():
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _render(name: str, prefix: list[str], entry: Path, windows: bool, runtime_dir: Path, rescue: str = "",
            folder: Path | None = None) -> str:
    note = (
        f"'{name}' is the historical name for '{PRIMARY} {' '.join(prefix)}'."
        if prefix
        else f"'{name}' is the historical name for '{PRIMARY}'."
    )
    prefix_str = ("".join(f'"{v}" ' for v in prefix)) if prefix else ""
    template = _WINDOWS_TEMPLATE if windows else _POSIX_TEMPLATE
    spelled = (lambda path: launcher_path(path, folder)) if windows and folder else str
    return template.format(note=note, entry=spelled(entry), prefix=prefix_str, runtime=spelled(runtime_dir),
                           rescue=rescue)


def _rescue(home: Path, target_bin: Path, windows: bool) -> str:
    """Where a cut-off update leaves the spare copy of the program (`updater_rescue`)."""
    spare = updater_rescue.script(resolve_state_dir(home))
    return launcher_path(spare, target_bin) if windows else str(spare)


def _is_stale_windows_ps1_shim(text: str) -> bool:
    """True when `text` looks like a pre-v2.3.0 PowerShell bin shim.

    Those stubs were three lines forwarding to a checkout twin that no
    longer exists (`$Target = '...03-INFRA/scripts/<name>.ps1'` plus
    `& $Target @args`). Real scripts such as a custom `agent-now.ps1`
    never contain that forwarding pattern and must be preserved.
    Unreadable bytes are never classified here; callers skip them.
    """
    lowered = text.lower()
    return (
        "$target" in lowered
        and "03-infra" in lowered
        and "scripts" in lowered
        and ".ps1" in lowered
        and "& $target" in lowered
    )


def _repair_launcher(launcher: Path, content: str, changed: list[str] | None) -> None:
    """Writes `content` to `launcher` unless the file already says exactly that.

    Unreadable is not "already right": a launcher saved by an editor as UTF-16 raised
    out of the guard cycle before anything was rewritten, so the one command this is
    here to repair stayed broken on every round. Atomic, because a crash mid-write
    must not leave a truncated launcher on PATH: a half launcher breaks every command
    using it.
    """
    try:
        current = launcher.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        current = None
    if current == content:
        return
    atomic_write_text(launcher, content)
    if changed is not None:
        changed.append(str(launcher))


def _is_engine_launcher(path: Path) -> bool:
    """True when this file carries the header this module writes, read from its first lines only.

    The folder also holds launchers of other tools (the Vault's secrets tool, a browser's), so the header is the
    whole test: a file without it is never deleted, whatever its name.
    """
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            head = "".join(handle.readline() for _ in range(3))
    except OSError:  # nexgen: allow reason="a file that cannot be read is not one this module wrote: it stays"
        return False
    return "NeXgen Engine" in head and GENERATED_HEADER in head


def _remove_retired_launchers(target_bin: Path, suffix: str, changed: list[str] | None) -> None:
    """Deletes the launchers this module wrote for names it no longer generates.

    A dropped verb kept its launcher forever: it still ran, and it answered "invalid choice". Only the files this
    module wrote go, recognised by the header; anything else in the folder belongs to someone else and stays.
    """
    current = {f"{name}{suffix}" for name in (PRIMARY, *LEGACY_ALIASES)}
    try:
        candidates = sorted(target_bin.iterdir())
    except OSError:  # nexgen: allow reason="a folder that cannot be listed has no retired launcher to remove here"
        return
    for candidate in candidates:
        if candidate.name in current or candidate.name.startswith("."):
            continue
        if suffix and not candidate.name.endswith(suffix):
            continue
        if not _is_engine_launcher(candidate):
            continue
        try:
            candidate.unlink()
        except OSError:  # nexgen: allow reason="a launcher that cannot go must not fail the whole sync: the next cycle tries again"
            continue
        if changed is not None:
            changed.append(str(candidate))


def _remove_stale_powershell_shims(target_bin: Path) -> None:
    """Remove only obsolete PowerShell forwarding stubs."""
    for name in [PRIMARY, *sorted(LEGACY_ALIASES)]:
        stale = target_bin / f"{name}.ps1"
        try:
            if not stale.is_file():
                continue
            try:
                text = stale.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if _is_stale_windows_ps1_shim(text):
                stale.unlink()
        except OSError:
            continue



def _write_launchers(
    target_bin: Path, suffix: str, entry: Path, windows: bool, runtime_dir: Path, rescue: str,
    changed: list[str] | None,
) -> list[str]:
    """Write and collect the current launchers."""
    installed: list[str] = []
    for name, prefix in [(PRIMARY, [])] + sorted(LEGACY_ALIASES.items()):
        launcher = target_bin / f"{name}{suffix}"
        if name in PERSONAL_NAMES and launcher.exists() and not _is_engine_launcher(launcher):
            continue  # the person's own launcher for this name is theirs: it stays
        content = _render(name, prefix, entry, windows, runtime_dir, rescue, target_bin)
        _repair_launcher(launcher, content, changed)
        ensure_executable(launcher)
        installed.append(str(launcher))

    return installed


def install_shims(
    scripts_dir: Path | None = None,
    bin_dir: Path | None = None,
    home: Path | None = None,
    changed: list[str] | None = None,
) -> list[str]:
    """Generates the launchers for the current platform and returns every launcher it manages.

    Pass a list as `changed` to learn which of them it actually (re)wrote: the guard
    used to answer that by hashing every file in `~/.local/bin` twice per cycle, which
    on a machine with three large CLIs there meant reading 829 MB every 30 minutes.

    When the engine runs from a package manager's site-packages the launchers are
    the package manager's: pipx and uv put theirs in `~/.local/bin`, and replacing
    them with these (which start whatever `python3` is on PATH, not the tool's own
    environment) would break the install on the first guard cycle. Nothing is
    written then. An explicit `bin_dir` is for tests and tools and is always honoured.

    It's idempotent: regenerating changes nothing if the content already
    matches, which is why the guard cycle can call it every round to
    silently repair a deleted or broken command.

    On Windows the canonical launchers are `.cmd` files. Pre-v2.3.0
    installs also left `<name>.ps1` stubs in the same directory pointing
    at checkout twins deleted in v2.3.0; PowerShell resolves those before
    the `.cmd` with the same stem, so every managed command breaks. Those
    stale stubs are removed when their content matches the old forwarding
    pattern. Anything else named `.ps1` is left alone.

    A launcher of a verb this engine dropped is removed too: it is recognised by
    the header `_render` writes, so a file that does not carry it — the Vault's
    own tools live in the same folder — is never deleted, whatever its name.
    """
    if bin_dir is None and installed_as_package():
        return []
    home_dir = resolve_home(home)
    target_bin = bin_dir or (home_dir / ".local" / "bin")
    target_bin.mkdir(parents=True, exist_ok=True)
    runtime_dir = resolve_runtime_dir(home_dir)

    base_scripts = scripts_dir or Path(__file__).resolve().parents[1]
    entry = base_scripts / "nexgen_core" / "cli" / "__init__.py"
    windows = sys.platform == "win32"
    suffix = ".cmd" if windows else ""

    installed = _write_launchers(target_bin, suffix, entry, windows, runtime_dir, _rescue(home_dir, target_bin, windows), changed)

    # A verb the engine dropped keeps its launcher forever otherwise: it still runs, and it answers "invalid
    # choice". Only the files this module wrote are taken back, recognised by the header; anything else in the
    # folder belongs to someone else and stays.
    _remove_retired_launchers(target_bin, suffix, changed)

    _remove_stale_powershell_shims(target_bin)

    return installed
