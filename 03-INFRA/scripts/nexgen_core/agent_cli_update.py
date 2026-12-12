"""Keeping the agent CLIs on this machine current: how each one is installed, and the way back.

One job: read the version of Claude Code, Codex, OpenCode, Antigravity and Gemini, ask npm
what the last one is, move the ones the engine may move, prove that `--version` still answers,
and put the previous version back when it does not. A CLI that fails never stops the others.

What is deliberately not moved: an installation by another package manager or by the CLI's
own installer. Those are detected and reported with the command a person runs, because the
engine cannot undo what it does not own.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from nexgen_core import folder_users
from nexgen_core.i18n import t
from nexgen_core.processes import no_window_kwargs, probe_environment

#: What "young enough to read a release note" means here, in seconds.
VERSION_TIMEOUT = 60
NPM_READ_TIMEOUT = 120
NPM_INSTALL_TIMEOUT = 600
NATIVE_UPDATE_TIMEOUT = 900

VERSION_RE = re.compile(r"(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)")
UNKNOWN = "skipped"
IN_USE = "in_use"
FAILURES = {"rolled_back", "broken", "error"}

Runner = Callable[..., tuple[int, str]]


@dataclass(frozen=True)
class CliSpec:
    """One CLI: the command it answers to, the npm package that may own it, its own updater."""

    name: str
    command: str
    package: str | None = None
    self_update: tuple[str, ...] = ()


CLIS: tuple[CliSpec, ...] = (
    CliSpec("claude", "claude", "@anthropic-ai/claude-code"),
    CliSpec("codex", "codex", "@openai/codex"),
    CliSpec("opencode", "opencode", "@opencode/cli"),
    CliSpec("gemini", "gemini", "@google/gemini-cli"),
    CliSpec("antigravity", "agy", None, ("update",)),
)


def _which(name: str) -> str | None:
    """Where a command is, through the same lookup `shutil` uses (tests replace this)."""
    return shutil.which(name)


def _default_runner(argv: Sequence[str], *, timeout: int, clean_home: bool = False) -> tuple[int, str]:
    """One child command: a closed stdin, no window, and never a traceback on the caller's hands."""
    def call(env: dict[str, str] | None) -> tuple[int, str]:
        try:
            done = subprocess.run(
                list(argv), capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout, stdin=subprocess.DEVNULL, check=False, env=env, **no_window_kwargs(),
            )
            return done.returncode, (done.stdout or "") + (done.stderr or "")
        except (OSError, subprocess.TimeoutExpired) as exc:
            return 1, f"{type(exc).__name__}: {exc}"

    if not clean_home:
        return call(None)
    with probe_environment() as env:
        return call(env)


def _version(text: str) -> str | None:
    """The first semver in a CLI's answer, or the trimmed line when it says something else."""
    match = VERSION_RE.search(text or "")
    if match:
        return match.group(1)
    first = next((line.strip() for line in (text or "").splitlines() if line.strip()), "")
    return first or None


def _npm() -> str | None:
    """The npm launcher on this platform: the `.cmd` shim is what Windows can start."""
    for name in ("npm.cmd", "npm") if os.name == "nt" else ("npm",):
        found = _which(name)
        if found:
            return found
    return None


def _npm_global(npm: str, package: str, runner: Runner) -> str | None:
    """The version npm owns globally for this package, None when npm does not own it."""
    code, text = runner([npm, "ls", "-g", "--depth=0", "--json", package],
                        timeout=NPM_READ_TIMEOUT, clean_home=False)
    if code != 0:
        return None
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start:end + 1] if start >= 0 and end > start else "{}")
        return str(data["dependencies"][package]["version"])
    except (ValueError, KeyError, TypeError):  # nexgen: allow reason="a package npm does not own is the ordinary native install this reports"
        return None


def _npm_latest(npm: str, package: str, runner: Runner) -> str | None:
    code, text = runner([npm, "view", package, "version"], timeout=NPM_READ_TIMEOUT, clean_home=False)
    if code != 0:
        return None
    match = VERSION_RE.search(text or "")
    return match.group(1) if match else None


def _npm_root(npm: str, runner: Runner) -> Path | None:
    """Where npm keeps global packages here, so a running node's script can be matched to its package."""
    code, text = runner([npm, "root", "-g"], timeout=NPM_READ_TIMEOUT, clean_home=False)
    if code != 0:
        return None
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return Path(lines[0]).expanduser() if lines else None


def _running_processes() -> list:
    """This machine's processes, or none when the system will not list them: an unproven use is not a use."""
    try:
        return folder_users.running()
    except Exception:  # nexgen: allow reason="an unreadable process list proves no use"  # noqa: BLE001
        return []


def _under(path: str, root: str) -> bool:
    """Whether a process path is the program or package itself: names alone are not enough."""
    left = os.path.normcase(os.path.realpath(path))
    right = os.path.normcase(os.path.realpath(root))
    return left == right or left.startswith(right + os.sep)


def _in_use(installed: dict, processes: list) -> bool:
    """Whether a process is using this CLI's own executable or package folder."""
    roots = [value for value in (installed.get("binary"), installed.get("package_root")) if value]
    return any(_under(path, root) for process in processes for path in getattr(process, "paths", ())
               for root in roots)


def in_use_decision(installed: dict, *, windows: bool, processes: list) -> tuple[bool, bool]:
    """One place for the platform difference: Windows waits for the file, Linux and macOS replace it.

    The first value says whether the CLI is in use; the second says whether the update must wait.
    On Windows a running program holds its files, so npm cannot replace them and the rollback cannot
    either. On Linux and macOS the running process keeps the old file and the new one takes its place,
    which is the only behaviour that ever updates a CLI on a server where one is always running.
    """
    used = _in_use(installed, processes)
    return used, bool(used and windows)


def _answers(spec: CliSpec, runner: Runner) -> tuple[bool, str | None, str]:
    """Does the installed command answer `--version` with a version, and what did it say."""
    binary = _which(spec.command)
    if not binary:
        return False, None, t("not installed")
    code, text = runner([binary, "--version"], timeout=VERSION_TIMEOUT, clean_home=True)
    version = _version(text) if code == 0 else None
    return bool(code == 0 and version), version, text[-300:]


def _brew_formula(binary: str) -> str | None:
    """The Homebrew formula behind an installed command, from its Cellar path or a brew prefix."""
    for candidate in (binary, str(Path(binary).resolve())):
        marker = "/Cellar/"
        if marker in candidate:
            formula = candidate.split(marker, 1)[1].split("/", 1)[0]
            return formula or None
    declared = os.environ.get("HOMEBREW_PREFIX", "").strip()
    for prefix in (declared, "/opt/homebrew/", "/usr/local/"):
        if prefix and binary.startswith(prefix):
            return Path(binary).name
    return None


def _installed(spec: CliSpec, npm: str | None, runner: Runner, npm_root: Path | None) -> dict:
    """One CLI's installation: absent, npm-global, Homebrew, or the product's own installer."""
    binary = _which(spec.command)
    if not binary:
        return {"installed": False, "method": "", "before": None}
    if spec.package and npm:
        owned = _npm_global(npm, spec.package, runner)
        if owned:
            package_root = (npm_root.joinpath(*spec.package.split("/")) if npm_root is not None else None)
            return {"installed": True, "method": "npm", "before": owned, "binary": binary,
                    "package_root": str(package_root) if package_root is not None else ""}
    formula = _brew_formula(binary)
    if formula:
        _answered, version, _why = _answers(spec, runner)
        return {"installed": True, "method": "package-manager", "before": version, "binary": binary,
                "formula": formula}
    _answered, version, _why = _answers(spec, runner)
    return {"installed": True, "method": "native", "before": version, "binary": binary}


def _npm_item(spec: CliSpec, npm: str, installed: dict, *, check: bool, runner: Runner,
              processes: list, windows: bool) -> dict:
    """One npm-owned CLI: read, update, verify, and roll back when the new version does not answer."""
    before = installed["before"]
    latest = _npm_latest(npm, spec.package, runner)
    used, wait = in_use_decision(installed, windows=windows, processes=processes)
    item = {"installed": True, "method": "npm", "before": before, "latest": latest, "after": before,
            "status": UNKNOWN, "why": "", "package": spec.package, "command": spec.command, "in_use": used}
    if not latest:
        item.update(status="error", why=t("the latest version could not be read from npm"))
        return item
    if before == latest:
        item["status"] = "up_to_date"
        if used:
            item["why"] = t("in use now; the running copy keeps the old file")
        return item
    if check:
        item["status"] = "would_update"
        return item
    if wait:
        item.update(status=IN_USE, why=t("in use, retrying next night"))
        return item

    code, said = runner([npm, "install", "-g", f"{spec.package}@{latest}"],
                        timeout=NPM_INSTALL_TIMEOUT, clean_home=False)
    after = _npm_global(npm, spec.package, runner)
    answered, version, why = _answers(spec, runner)
    item["after"] = after or version
    if code == 0 and after == latest and answered:
        item["status"] = "updated"
        if used:
            item["why"] = t("in use now; the running copy keeps the old file")
        return item

    item["why"] = (said or why)[-300:]
    rollback_code, _rollback_said = runner([npm, "install", "-g", f"{spec.package}@{before}"],
                                           timeout=NPM_INSTALL_TIMEOUT, clean_home=False)
    back = _npm_global(npm, spec.package, runner)
    answered_back, version_back, _ = _answers(spec, runner)
    item["after"] = back or version_back
    item["status"] = "rolled_back" if rollback_code == 0 and answered_back else "broken"
    if used:
        item["why"] += " " + t("in use now; the running copy keeps the old file")
    return item


def _self_update_item(spec: CliSpec, installed: dict, *, check: bool, runner: Runner,
                      processes: list, windows: bool) -> dict:
    """A CLI that updates itself: keep a copy of its binary, and put it back if it stops answering."""
    binary = Path(installed["binary"])
    _answered, before, _why = _answers(spec, runner)
    used, wait = in_use_decision(installed, windows=windows, processes=processes)
    item = {"installed": True, "method": "native", "before": before, "latest": None, "after": before,
            "status": UNKNOWN, "command": spec.command, "in_use": used,
            "why": t("this CLI updates itself; no dry check of the latest version is possible")}
    if check:
        item["status"] = "would_update"
        return item
    if wait:
        item.update(status=IN_USE, why=t("in use, retrying next night"))
        return item
    backup = binary.with_name(binary.name + ".bak-nightly-update")
    try:
        shutil.copy2(binary, backup)
    except OSError as exc:
        item.update(status="error", why=t("the current binary could not be copied aside: {error}", error=exc))
        return item
    code, said = runner([str(binary), *spec.self_update], timeout=NATIVE_UPDATE_TIMEOUT, clean_home=False)
    answered_after, after, why = _answers(spec, runner)
    item["after"] = after or before
    if code == 0 and answered_after:
        item["status"] = "updated" if after != before else "up_to_date"
        if used:
            item["why"] = t("in use now; the running copy keeps the old file")
        backup.unlink(missing_ok=True)
        return item
    item["why"] = (said or why)[-300:]
    try:
        shutil.copy2(backup, binary)
        backup.unlink(missing_ok=True)
    except OSError as exc:
        item.update(status="broken", why=t("the update failed and the previous binary could not be restored: {error}",
                                          error=exc))
        return item
    restored, _version_after, _ = _answers(spec, runner)
    item["status"] = "rolled_back" if restored else "broken"
    item["after"] = before
    if used:
        item["why"] += " " + t("in use now; the running copy keeps the old file")
    return item


def _one(spec: CliSpec, *, check: bool, npm: str | None, runner: Runner, npm_root: Path | None,
         processes: list, windows: bool) -> dict:
    """The answer for one CLI; the caller turns it into a line and never lets it stop the loop."""
    installed = _installed(spec, npm, runner, npm_root)
    if not installed["installed"]:
        return {"installed": False, "method": "", "before": None, "latest": None, "after": None,
                "status": UNKNOWN, "why": t("not installed here")}
    if installed["method"] == "npm" and spec.package:
        return _npm_item(spec, npm, installed, check=check, runner=runner, processes=processes, windows=windows)
    if spec.self_update:
        return _self_update_item(spec, installed, check=check, runner=runner, processes=processes,
                                 windows=windows)
    if installed["method"] == "package-manager":
        function = installed.get("formula", spec.command)
        return {"installed": True, "method": "package-manager", "before": installed.get("before"),
                "latest": None, "after": installed.get("before"), "status": UNKNOWN, "command": spec.command,
                "why": t("installed by Homebrew: update it with 'brew upgrade {formula}'",
                         formula=function)}
    return {"installed": True, "method": "native", "before": installed.get("before"), "latest": None,
            "after": installed.get("before"), "status": UNKNOWN, "command": spec.command,
            "why": t("installed by its own installer: update it with '{command} update'", command=spec.command)}


def run(*, only: Sequence[str] = (), check: bool = False, runner: Runner | None = None,
        processes: list | None = None, windows: bool | None = None) -> dict:
    """Every installed CLI, or the selected ones: what was found, what moved, and what is left to a person."""
    runner = runner or _default_runner
    wanted = {name.casefold() for name in only}
    npm = _npm()
    npm_root = _npm_root(npm, runner) if npm else None
    running = _running_processes() if processes is None else list(processes)
    windows = os.name == "nt" if windows is None else windows
    items: dict[str, dict] = {}
    for spec in CLIS:
        if wanted and spec.name not in wanted:
            continue
        try:
            items[spec.name] = _one(spec, check=check, npm=npm, runner=runner, npm_root=npm_root,
                                    processes=running, windows=windows)
        except Exception as exc:  # noqa: BLE001 - one CLI's surprise is its own line, never the end of the pass
            items[spec.name] = {"installed": True, "method": "", "before": None, "latest": None, "after": None,
                                "status": "error", "why": f"{type(exc).__name__}: {exc}"}
    failed = any(item.get("status") in FAILURES for item in items.values())
    return {"result": "problems" if failed else "ok", "items": items}
