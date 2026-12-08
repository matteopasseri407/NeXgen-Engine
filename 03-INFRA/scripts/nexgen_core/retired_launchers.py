"""What pointed at a launcher the engine retired: found, and rewritten when there is one safe answer.

One job: a menu entry whose `Exec` names a file that is gone is hidden by the desktop, so retiring a launcher
must not take the person's icons with it. Only `agent-chrome` wrapped a program of the person's (their Chrome,
with a profile); it is replaced by that program with the same profile and without the debug port. Everything
else, and every case with a doubt, is left as it is for the doctor to name.
"""
from __future__ import annotations

import os
import re
import shutil
from collections.abc import Callable
from pathlib import Path

from nexgen_core.files import atomic_write_text, backup_file
from nexgen_core.i18n import t

#: Every launcher name an earlier engine generated and this one does not.
RETIRED = ("agent-chrome", "council", "firecrawl-local")
_CHROME = "agent-chrome"
#: The order in which the retired launcher looked for the browser on Linux.
_BROWSERS = ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser")
#: Verbs of the launcher itself: an entry using one did not just open a window.
_LAUNCHER_ONLY = frozenset({"--ensure", "--heal", "--help", "-h"})
_KEY_LINE = re.compile(r"^(Exec|TryExec)(\s*=\s*)(.*?)(\r?)$")
_PROGRAM = re.compile(r'^(?:"([^"]*)"|(\S+))(.*)$')
_DEBUG_FLAG = re.compile(r'\s+"?--remote-debugging-[a-z-]+(?:=(?:"[^"]*"|[^\s"]*))?"?')


def missing(home: Path) -> list[str]:
    """The retired names with no file behind them in `~/.local/bin`: one that exists is somebody's own."""
    bin_dir = home / ".local" / "bin"
    return [name for name in RETIRED if not any((bin_dir / f"{name}{end}").exists() for end in ("", ".cmd"))]


def _desktop_folder(home: Path) -> Path:
    """The person's desktop folder, under its localised name when `user-dirs.dirs` gives one."""
    config = home / ".config" / "user-dirs.dirs"
    if config.is_file():
        match = re.search(r'^XDG_DESKTOP_DIR="\$HOME/([^"]+)"', config.read_text(encoding="utf-8", errors="replace"), re.M)
        if match:
            return home / match.group(1)
    return home / "Desktop"


def desktop_entries(home: Path) -> list[Path]:
    """The person's own `.desktop` files: menu, autostart and desktop folder."""
    applications = home / ".local" / "share" / "applications"
    found = list(applications.rglob("*.desktop")) if applications.is_dir() else []
    for folder in (home / ".config" / "autostart", _desktop_folder(home)):
        found += list(folder.glob("*.desktop")) if folder.is_dir() else []
    return sorted(path for path in set(found) if path.is_file())


def _paths_of(home: Path, name: str) -> set[str]:
    launcher = home / ".local" / "bin" / name
    return {str(launcher), launcher.as_posix(), f"~/.local/bin/{name}", f"$HOME/.local/bin/{name}"}


def _named_in(value: str, home: Path, name: str) -> bool:
    """Whether one `Exec` value runs this launcher: its path anywhere, or its bare name as the program."""
    tokens = [token for token in re.split(r"[\s\"';]+", value) if token]
    if any(token in _paths_of(home, name) for token in tokens):
        return True
    return bool(tokens) and tokens[0] == name and shutil.which(name) is None


def references(text: str, home: Path, names: list[str]) -> list[str]:
    """The retired names that the `Exec` and `TryExec` lines of one entry run."""
    values = [match.group(3) for line in text.split("\n") if (match := _KEY_LINE.match(line))]
    return [name for name in names if any(_named_in(value, home, name) for value in values)]


def _quoted(argument: str) -> str | None:
    """The argument as the desktop entry format takes it, or None when it needs escaping we will not guess."""
    if any(mark in argument for mark in '"`$%'):
        return None
    return f'"{argument}"' if any(char.isspace() for char in argument) else argument


def _replacement(home: Path) -> tuple[str, str] | None:
    """The browser the launcher started and the profile argument it gave it; None when either is unknown."""
    browser = next((found for name in _BROWSERS if (found := shutil.which(name))), None)
    if browser is None:
        return None
    profile = Path(os.environ.get("AGENT_CHROME_PROFILE") or home / ".config" / "chrome-agent-debug")
    argument = _quoted(f"--user-data-dir={profile.as_posix()}") if profile.is_dir() else ""
    program = _quoted(browser)
    return (program, argument) if program and argument is not None else None


def _rewrite_line(line: str, home: Path, replacement: tuple[str, str]) -> str | None:
    """One line pointed at the browser; the line itself when it does not name the launcher; None when unsure."""
    match = _KEY_LINE.match(line)
    if not match or not _named_in(match.group(3), home, _CHROME):
        return line
    key, equals, value, end = match.groups()
    command = _PROGRAM.match(value)
    if not command:
        return None
    program, rest = command.group(1) or command.group(2), command.group(3)
    if program != _CHROME and program not in _paths_of(home, _CHROME):
        return None  # something else runs the launcher (env, sh -c): not ours to rewrite
    if any(token.strip('"') in _LAUNCHER_ONLY for token in rest.split()) or (rest and not rest[0].isspace()):
        return None
    browser, profile = replacement
    if key == "TryExec":
        return f"{key}{equals}{browser}{end}" if not rest.strip() else None
    own_profile = "--user-data-dir" in rest
    if not own_profile and not profile:
        return None  # the profile the launcher used is not there: which one to open is a guess
    added = [browser, *([] if own_profile else [profile]), "--no-first-run", "--class=Google-chrome"]
    return f"{key}{equals}{' '.join(added)}{_DEBUG_FLAG.sub('', rest)}{end}"


def _rewritten(text: str, home: Path) -> str | None:
    """The whole entry pointed at the browser, or None when any line of it cannot be decided."""
    replacement = _replacement(home)
    if replacement is None:
        return None
    lines = [_rewrite_line(line, home, replacement) for line in text.split("\n")]
    return None if None in lines else "\n".join(lines)


def _repair(entry: Path, home: Path, log: Callable[[str], None]) -> None:
    """Rewrites one entry, with a copy of the old one beside it; a doubt leaves it untouched."""
    if entry.is_symlink():
        return  # the real file lives wherever its owner keeps it
    try:
        text = entry.read_bytes().decode("utf-8")
        if not references(text, home, [_CHROME]):
            return
        new_text = _rewritten(text, home)
        if new_text is None or new_text == text:
            return
        copy = backup_file(entry, tag="retired-launcher")
        atomic_write_text(entry, new_text, newline="")
    except (OSError, UnicodeDecodeError) as exc:  # nexgen: allow reason="one entry that cannot be rewritten must not stop the cycle; the doctor keeps naming it"
        log(t("Menu entry {name} was not rewritten ({error})", name=entry.name, error=type(exc).__name__))
        return
    log(t("Menu entry {name} now starts the browser itself, not the removed '{launcher}'; the old one is {copy}",
          name=entry.name, launcher=_CHROME, copy=copy.name if copy else "-"))


def repair_desktop_entries(home: Path, log: Callable[[str], None]) -> None:
    """Points the person's entries away from the retired browser launcher, once it is gone."""
    if _CHROME not in missing(home):
        return
    for entry in desktop_entries(home):
        _repair(entry, home, log)
