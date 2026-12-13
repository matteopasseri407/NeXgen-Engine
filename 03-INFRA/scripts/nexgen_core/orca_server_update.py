"""The headless Orca server update: from a released package to a restart that answers, and back.

One job: when this Linux machine runs Orca as a server from a user unit, compare the version in
that unit with the newest release of `stablyai/orca`, verify the package's sha256, unpack it,
point the unit at it, restart it, and put the previous unit back when the new one does not
report itself ready. The desktop app has its own updater and is never touched: no user unit,
no update.

Used by the optional nightly pass; also runs alone with `nexgen nightly run --only orca`.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import tarfile
import time
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home, resolve_state_dir
from nexgen_core.processes import no_window_kwargs

REPO = "stablyai/orca"
SUMS_ASSET = "orca-server-sha256sums.txt"
TAG_RE = re.compile(r"^v(\d+\.\d+\.\d+)$")
UNIT_EXEC_RE = re.compile(r"^ExecStart=-?(\S*[\\/]orca-server-v([^\\/\s]+)[\\/]bin[\\/]orca-ide)\b", re.MULTILINE)
HEALTH_TIMEOUT = 180
HEALTH_INTERVAL = 10

Command = Callable[..., tuple[int, str]]
Health = Callable[[Path, str], tuple[bool, str]]


@dataclass(frozen=True)
class Install:
    """Where the server unit keeps the release it runs."""

    unit: Path
    directory: Path
    version: str


def _expand(value: str, home: Path) -> str:
    for prefix in ("%h", "${HOME}", "$HOME", "~"):
        if value.startswith(prefix):
            return str(home) + value[len(prefix):]
    return value


def find_install(home: Path) -> Install | None:
    """The user unit that runs a released `orca-server-v*` tree, or None on a desktop install.

    The pattern takes either separator, so the same unit text is read the same way on every
    system; `run` decides whether this system keeps user units at all.
    """
    unit_dir = home / ".config" / "systemd" / "user"
    for unit in sorted(unit_dir.glob("*.service")):
        try:
            text = unit.read_text(encoding="utf-8", errors="replace")
        except OSError:  # nexgen: allow reason="a unit that cannot be read is not evidence of a server install"
            continue
        match = UNIT_EXEC_RE.search(text)
        if match:
            executable = Path(_expand(match.group(1), home))
            return Install(unit=unit, directory=executable.parent.parent, version=match.group(2))
    return None


def _systemd_host() -> bool:
    """Whether this system keeps user units at all: only Linux runs Orca as a server from one."""
    return platform.system() == "Linux"


def _arch() -> str:
    """The release's name for this machine's architecture."""
    machine = platform.machine().lower()
    return {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(machine, machine)


def _asset(arch: str | None = None) -> str:
    return f"orca-server-linux-{arch or _arch()}.tar.gz"


def _fetch_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                   "User-Agent": "nexgen-nightly"})
    with urllib.request.urlopen(request, timeout=30) as reply:
        return json.load(reply)


def _fetch_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "nexgen-nightly"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        return reply.read().decode("utf-8", "replace")


def _download(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "nexgen-nightly"})
    with urllib.request.urlopen(request, timeout=300) as reply, open(destination, "wb") as handle:
        shutil.copyfileobj(reply, handle)


def _latest(fetch_json: Callable[[str], dict]) -> str:
    data = fetch_json(f"https://api.github.com/repos/{REPO}/releases/latest")
    tag = str((data or {}).get("tag_name", ""))
    match = TAG_RE.match(tag)
    if not match:
        raise ValueError(t("the newest release tag is not a version: {tag}", tag=tag or "?"))
    return match.group(1)


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(piece) for piece in re.findall(r"\d+", version))


def _expected_sha(sums: str, asset: str) -> str | None:
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == asset:
            return parts[0]
    return None


def _extract(package: Path, destination: Path) -> None:
    """Unpack a verified package without letting a member escape the destination."""
    root = destination.resolve()
    with tarfile.open(package, "r:gz", encoding="utf-8") as archive:
        for member in archive.getmembers():
            target = (root / member.name).resolve()
            if not target.is_relative_to(root):
                raise ValueError(t("the package names a file outside its folder: {name}", name=member.name))
        try:
            archive.extractall(destination, filter="data")
        except TypeError:  # Python without the extraction filter (older 3.11 builds)
            archive.extractall(destination)


def _default_run(argv: Sequence[str], *, timeout: int = 120,
                 env: dict[str, str] | None = None) -> tuple[int, str]:
    try:
        done = subprocess.run(list(argv), capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, stdin=subprocess.DEVNULL, check=False, env=env, **no_window_kwargs())
        return done.returncode, (done.stdout or "") + (done.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, f"{type(exc).__name__}: {exc}"


def _restart(run: Command, unit: Path) -> tuple[int, str]:
    run(["systemctl", "--user", "daemon-reload"], timeout=60)
    return run(["systemctl", "--user", "restart", unit.name], timeout=150)


def _healthy(directory: Path, version: str, *, home: Path | None = None,
             wait: int = HEALTH_TIMEOUT, interval: int = HEALTH_INTERVAL,
             sleep: Callable[[float], None] = time.sleep) -> tuple[bool, str]:
    """Ask the restarted server, until it says it is ready at the new version or time runs out."""
    binary = directory / "bin" / "orca-ide"
    environment = dict(os.environ)
    if home is not None:
        environment["ORCA_USER_DATA_PATH"] = str(home / ".config" / "orca")
    deadline = time.monotonic() + wait
    last = ""
    while True:
        code, text = _default_run([str(binary), "status", "--json"], timeout=40, env=environment)
        if code == 0:
            try:
                runtime = json.loads(text or "{}").get("result", {}).get("runtime", {})
                last = f"{runtime.get('state')} {runtime.get('appVersion')}"
                if runtime.get("state") == "ready" and runtime.get("reachable") and runtime.get("appVersion") == version:
                    return True, last
            except (ValueError, AttributeError):  # nexgen: allow reason="a reply that is not the expected JSON is a server not ready yet"
                last = text[-200:]
        else:
            last = text[-200:]
        if time.monotonic() >= deadline:
            return False, last
        sleep(interval)


def _cleanup(cache: Path, *files: Path) -> None:
    for path in files:
        try:
            path.unlink()
        except OSError:  # nexgen: allow reason="a cache file that cannot be removed costs disk, never correctness"
            pass
    try:
        cache.rmdir()
    except OSError:  # nexgen: allow reason="the cache folder may hold another run's file"
        pass


def _prune(directory: Path, keep: set[Path]) -> None:
    for candidate in directory.glob("orca-server-v*"):
        if candidate.is_dir() and candidate.resolve() not in {path.resolve() for path in keep}:
            shutil.rmtree(candidate, ignore_errors=True)


def _unpack(install: Install, latest: str, *, state: Path, fetch_text: Callable[[str], str],
            download: Callable[[str, Path], None]) -> Path:
    """Fetch and verify the package, then unpack it beside the current release. Raises on any refusal."""
    asset = _asset()
    cache = state / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    package, sums_file = cache / asset, cache / SUMS_ASSET
    base = f"https://github.com/{REPO}/releases/download/v{latest}"
    try:
        download(f"{base}/{asset}", package)
        with open(sums_file, "w", encoding="utf-8") as handle:
            handle.write(fetch_text(f"{base}/{SUMS_ASSET}"))
        expected = _expected_sha(sums_file.read_text(encoding="utf-8"), asset)
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        if not expected or digest != expected:
            raise ValueError(t("the package's sha256 does not match the published one"))
        new_dir = install.directory.parent / f"orca-server-v{latest}"
        staging = new_dir.with_name(new_dir.name + ".tmp")
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        _extract(package, staging)
        if not os.access(staging / "bin" / "orca-ide", os.X_OK):
            shutil.rmtree(staging, ignore_errors=True)
            raise ValueError(t("the package has no executable bin/orca-ide"))
        shutil.rmtree(new_dir, ignore_errors=True)
        os.replace(staging, new_dir)
        return new_dir
    finally:
        _cleanup(cache, package, sums_file)


def _apply(install: Install, latest: str, result: dict, *, state: Path, home: Path,
           run_command: Command, fetch_text: Callable[[str], str],
           download: Callable[[str, Path], None], health: Health | None) -> dict:
    """Point the unit at the verified release, prove it is healthy, and undo the move when it is not."""
    try:
        new_dir = _unpack(install, latest, state=state, fetch_text=fetch_text, download=download)
    except Exception as exc:  # noqa: BLE001 - a download, a checksum or an archive that fails is a result
        return {**result, "status": "error", "why": f"{type(exc).__name__}: {exc}"}
    backup = install.unit.with_name(install.unit.name + f".bak-nightly-{install.version}")
    original = install.unit.read_text(encoding="utf-8")
    atomic_write_text(backup, original)
    atomic_write_text(install.unit, original.replace(str(install.directory), str(new_dir)))
    _restart(run_command, install.unit)
    healthy = health or (lambda directory, version: _healthy(directory, version, home=home))
    ok, said = healthy(new_dir, latest)
    if not ok:
        atomic_write_text(install.unit, original)
        _restart(run_command, install.unit)
        back, back_said = healthy(install.directory, install.version)
        backup.unlink(missing_ok=True)
        return {**result, "status": "rolled_back" if back else "broken", "after": install.version,
                "why": f"{said}; back: {back_said}"}
    backup.unlink(missing_ok=True)
    _prune(install.directory.parent, {new_dir, install.directory})
    return {**result, "status": "updated", "after": latest}


def run(*, home: Path | None = None, state_dir: Path | None = None, check: bool = False,
        runner: Command | None = None, fetch_json: Callable[[str], dict] | None = None,
        fetch_text: Callable[[str], str] | None = None,
        download: Callable[[str, Path], None] | None = None,
        health: Health | None = None) -> dict:
    """One update attempt: `skipped`, `up_to_date`, `would_update`, `updated`, `rolled_back`, `broken` or `error`."""
    run_command = runner or _default_run
    fetch_json = fetch_json or _fetch_json
    fetch_text = fetch_text or _fetch_text
    download = download or _download
    home = resolve_home(home)
    state = resolve_state_dir(home, override=state_dir)
    if not _systemd_host():
        return {"status": "skipped", "why": t("the Orca server update runs only on Linux, where a user unit can run it")}
    install = find_install(home)
    if install is None:
        return {"status": "skipped", "why": t("no Orca server unit runs on this machine")}
    try:
        latest = _latest(fetch_json)
    except Exception as exc:  # noqa: BLE001 - a release that cannot be read is an answer, not a crash
        return {"status": "error", "before": install.version, "latest": None, "why": str(exc)}
    result = {"before": install.version, "latest": latest, "after": install.version, "unit": str(install.unit)}
    if _key(latest) <= _key(install.version):
        return {**result, "status": "up_to_date"}
    if check:
        return {**result, "status": "would_update"}
    return _apply(install, latest, result, state=state, home=home, run_command=run_command,
                  fetch_text=fetch_text, download=download, health=health)
