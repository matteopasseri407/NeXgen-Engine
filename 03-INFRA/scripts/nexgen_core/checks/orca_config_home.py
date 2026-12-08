"""An Orca service that keeps its configuration somewhere else than the user does.

One job: when the user unit that runs the Orca server sets its own `XDG_CONFIG_HOME`, name what exists in the
user's `~/.config` that its bots therefore do not see, with the link that gives it to them. Read-only: the
folder was chosen by whoever wrote the unit, and this engine writes none of the files that would be linked
during a sync.

Seen on a real server: `gh` looked for its sign-in under the service's folder, and the per-machine files in
`environment.d` never reached the bots.
"""
from __future__ import annotations

import shlex
from pathlib import Path

from nexgen_core.checks import orca_checks
from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity

VARIABLE = "XDG_CONFIG_HOME"
#: What a bot reads from the configuration folder: the GitHub sign-in, git, OpenCode's configuration, and the
#: session variables (compared file by file).
SHARED = ("gh", "git", "opencode")
SESSION_DIR = "environment.d"


def _expand(value: str, home: Path) -> str:
    for prefix in ("%h", "${HOME}", "$HOME", "~"):
        if value.startswith(prefix):
            return str(home) + value[len(prefix):]
    return value


def _assigned(text: str) -> str | None:
    """The value this piece of a unit gives `XDG_CONFIG_HOME`, or None."""
    try:
        words = shlex.split(text)
    except ValueError:  # nexgen: allow reason="an unbalanced quote is systemd's to report; the plain words still show the variable"
        words = text.split()
    found = [word.partition("=")[2] for word in words if word.startswith(f"{VARIABLE}=")]
    return found[-1] if found else None


def _lines(path: Path) -> list[str]:
    try:
        return [line.strip() for line in path.read_text(encoding="utf-8", errors="replace").splitlines()]
    except OSError:  # nexgen: allow reason="a drop-in or environment file that cannot be read declares nothing here"
        return []


def _service_config_home(unit: Path, home: Path) -> Path | None:
    """What the unit, its drop-ins and its environment files set; the last assignment wins."""
    value = None
    for source in (unit, *sorted((unit.parent / f"{unit.name}.d").glob("*.conf"))):
        for line in _lines(source):
            key, _, rest = line.partition("=")
            if key == "Environment" or key.startswith("ExecStart"):
                value = _assigned(rest) or value
            elif key == "EnvironmentFile":
                for entry in _lines(Path(_expand(rest.lstrip("-"), home))):
                    value = _assigned(entry) or value
    return Path(_expand(value, home)) if value else None


def _missing(user: Path, service: Path) -> list[Path]:
    """Paths relative to the configuration folder that the user has and the service does not."""
    found = [Path(name) for name in SHARED if (user / name).exists() and not (service / name).exists()]
    session = sorted((user / SESSION_DIR).glob("*.conf"))
    if session and not (service / SESSION_DIR).exists():
        return [*found, Path(SESSION_DIR)]
    return found + [Path(SESSION_DIR, f.name) for f in session if not (service / SESSION_DIR / f.name).exists()]


def check_orca_config_home(home: Path) -> CheckOutcome | None:
    """None unless a user unit runs the Orca server with a configuration folder of its own."""
    if not orca_checks._linux():
        return None
    user = home / ".config"
    for unit in orca_checks._units_serving_orca(user / "systemd" / "user"):
        service = _service_config_home(unit, home)
        if service is None or service.resolve() == user.resolve():
            continue
        missing = _missing(user, service)
        if not missing:
            return CheckOutcome(id="orca.config_home", severity=Severity.OK, message=t(
                "The Orca service has its own configuration folder, and its bots find there what you have."))
        commands = [] if service.is_dir() else [shlex.join(["mkdir", "-p", service.as_posix()])]
        commands += [shlex.join(["ln", "-s", (user / item).as_posix(), (service / item).as_posix()]) for item in missing]
        return CheckOutcome(
            id="orca.config_home", severity=Severity.WARN,
            message=t("The Orca service ({unit}) keeps its configuration in {service}, not in {user}, so its bots "
                      "do not see: {names}.", unit=unit.name, service=service.as_posix(), user=user.as_posix(),
                      names=", ".join(item.as_posix() for item in missing)),
            action=t("Run: {commands}. Then start a new bot chat.", commands=" && ".join(commands)),
        )
    return None
