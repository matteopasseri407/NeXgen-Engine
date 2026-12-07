"""Module declaration models and parsing, shared by the module catalog."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from nexgen_core.config import ConfigError

MODULE_KINDS = ("core", "connector", "service", "feature")
MODULE_STATES = ("absent", "local", "remote")
SCHEMA_VERSIONS = (1, 2)
STATE_SCHEMA_VERSIONS = (1, 2)

# Filename a repository uses to declare itself a module.
MODULE_MANIFEST = "nexgen-module.yaml"

# Where a module's declaration applies. This belongs to the module, not to the
# person typing the command: whether a thing can run on any machine is a
# property of the thing. A hardware-bound tool owns a keyboard, a microphone and a
# GPU and would not run on a headless server; an MCP connector runs anywhere.
#
# External modules default to `host`, which is the safe end: a declaration
# that stays where it was made cannot switch on a module somewhere it was
# never meant to be. The engine's own catalog defaults to `shared`, because
# those are network services and that is what they have always been.
MODULE_SCOPES = ("host", "shared")

# Integrations a module can ask the CLI runtimes for. Each name maps to a
# method the runtime adapters already implement; a module never supplies code.
RUNTIME_HOOKS = ("guardrail",)

#: How a third-party component of a module is pinned, and how the newest release is learned.
UPSTREAM_KINDS = ("docker", "npm")
UPSTREAM_COMPARE = ("patch", "minor", "build:<N>")
#: ``build:<N>``: a build-counter release that is news on a new minor, or once the pin is N builds behind.
BUILD_COMPARE_RE = re.compile(r"build:([1-9][0-9]*)")
UPSTREAM_LATEST_SOURCES = ("npm", "git-tags")
_UPSTREAM_KEYS = ("name", "kind", "pinned_in", "latest", "image", "package", "pattern", "compare")

_PROVIDES_KEYS = ("shims", "systemd_units", "runtime_hooks", "config_files", "compose_file")
_REQUIRES_KEYS = ("binaries", "devices", "groups", "paths", "gpu_mb", "setup")


@dataclass(frozen=True)
class ModuleProvides:
    """What the engine installs on a module's behalf.

    Declarative on purpose: every entry names a primitive the engine already
    owns (shims.py, scheduler.py, runtimes/), so hosting a new kind of module
    is a vocabulary change and not a new execution path.
    """

    # name -> executable it should run. A name alone would not be enough: a
    # module's command often lives in its own venv, not in its source tree.
    shims: tuple[tuple[str, str], ...] = ()
    systemd_units: tuple[str, ...] = ()
    runtime_hooks: tuple[str, ...] = ()
    # source (relative to the module) -> destination on this machine. For the
    # small user-level files a module needs dropped somewhere specific, like a
    # PipeWire fragment. Not a package manager: anything heavy belongs to the
    # module's own setup, which the engine reports rather than runs.
    config_files: tuple[tuple[str, str], ...] = ()
    # A docker-compose.yml the module ships, deployed under the engine's stack
    # root as `stack`. Without this an external module could name a `stack`
    # the engine has never heard of and get silence.
    compose_file: str = ""

    def __bool__(self) -> bool:
        return bool(
            self.shims or self.systemd_units or self.runtime_hooks
            or self.config_files or self.compose_file
        )


@dataclass(frozen=True)
class ModuleRequires:
    """Preconditions for a module to be usable, verified rather than assumed.

    A module whose requirements are unmet must be named as such: half-installed
    and silent is the state that costs the most to diagnose.
    """

    binaries: tuple[str, ...] = ()
    devices: tuple[str, ...] = ()
    groups: tuple[str, ...] = ()
    paths: tuple[str, ...] = ()
    gpu_mb: int = 0
    # What to run to provision what `paths` asks for. The engine never runs it:
    # a module that needs 17 GB of virtualenvs and model weights is not
    # something to trigger from a timer behind someone's back. It is printed
    # when a path is missing, so "not provisioned" stops being invisible.
    setup: str = ""

    def __bool__(self) -> bool:
        return bool(
            self.binaries or self.devices or self.groups or self.paths or self.gpu_mb or self.setup
        )


@dataclass(frozen=True)
class ModuleUpstream:
    """A third-party component a module carries, and where its version is pinned.

    A module says what it is made of, so the update machinery does not have to know that n8n
    is a Docker image whose release number is n8n's npm version, or that Playwright's
    version is a constant inside a launcher script. Declarative: it names a file to read and a
    source to ask, and nothing here fetches or rewrites anything.
    """

    name: str
    #: ``docker`` (the tag of ``image`` in ``pinned_in``) or ``npm`` (``pattern`` applied to ``pinned_in``).
    kind: str
    #: The file holding the pin, relative to the engine (or to the module's own source).
    pinned_in: str
    #: Where the newest release is read: ``npm:<package>`` or ``git-tags:<owner/repo>``.
    latest: str
    image: str = ""
    package: str = ""
    #: ``npm`` only: a regex whose first group is the pinned version.
    pattern: str = ""
    #: ``minor`` for a rolling release whose patch number is a build counter: only a new minor is news.
    #: ``build:<N>`` for the same kind of release when falling N builds behind should still be news.
    compare: str = "patch"


def _str_tuple(value: Any, path: Path, mid: str, field_name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ConfigError(f"{path}: module '{mid}' field '{field_name}' must be a list")
    return tuple(str(v) for v in value)


def _stays_inside(declared: str) -> bool:
    """Whether a path a catalog declares is relative and never climbs out of its owner.

    Judged by both path flavors at once: the catalog is shared between machines, and a spelling the
    host's own flavor does not call absolute (``/etc/hosts`` on Windows, ``C:\\x`` on Linux) is still
    one the other flavor would resolve outside the engine.
    """
    posix, windows = PurePosixPath(declared), PureWindowsPath(declared)
    if declared.startswith(("~", "/", "\\")) or windows.drive or windows.root or posix.is_absolute():
        return False
    return ".." not in posix.parts and ".." not in windows.parts


def _parse_upstream(spec: Any, path: Path, mid: str) -> tuple[ModuleUpstream, ...]:
    if not spec:
        return ()
    if not isinstance(spec, list):
        raise ConfigError(f"{path}: module '{mid}' field 'upstream' must be a list")
    parsed: list[ModuleUpstream] = []
    for index, item in enumerate(spec):
        where = f"{path}: module '{mid}' upstream #{index + 1}"
        if not isinstance(item, dict):
            raise ConfigError(f"{where} must be a map")
        unknown = sorted(set(item) - set(_UPSTREAM_KEYS))
        if unknown:
            raise ConfigError(f"{where} declares unknown fields {unknown}")
        values = {key: str(item.get(key) or "").strip() for key in _UPSTREAM_KEYS}
        for required in ("name", "kind", "pinned_in", "latest"):
            if not values[required]:
                raise ConfigError(f"{where} is missing '{required}'")
        if values["kind"] not in UPSTREAM_KINDS:
            raise ConfigError(f"{where} has unknown kind '{values['kind']}'; expected one of {list(UPSTREAM_KINDS)}")
        if not _stays_inside(values["pinned_in"]):
            raise ConfigError(f"{where}: 'pinned_in' must stay inside the engine or the module, got '{values['pinned_in']}'")
        source, _, argument = values["latest"].partition(":")
        if source not in UPSTREAM_LATEST_SOURCES or not argument:
            raise ConfigError(f"{where}: 'latest' must be one of {[f'{s}:<name>' for s in UPSTREAM_LATEST_SOURCES]}")
        if values["compare"] and values["compare"] not in ("patch", "minor") \
                and not BUILD_COMPARE_RE.fullmatch(values["compare"]):
            raise ConfigError(f"{where}: 'compare' must be one of {list(UPSTREAM_COMPARE)}")
        if values["kind"] == "docker" and not values["image"]:
            raise ConfigError(f"{where} is a docker component and needs 'image'")
        if values["kind"] == "npm":
            if not values["package"] or not values["pattern"]:
                raise ConfigError(f"{where} is an npm component and needs 'package' and 'pattern'")
            try:
                groups = re.compile(values["pattern"]).groups
            except re.error as exc:
                raise ConfigError(f"{where}: 'pattern' is not a valid regex ({exc})") from exc
            if groups < 1:
                raise ConfigError(f"{where}: 'pattern' needs a group around the version")
        parsed.append(ModuleUpstream(
            name=values["name"], kind=values["kind"], pinned_in=values["pinned_in"], latest=values["latest"],
            image=values["image"], package=values["package"], pattern=values["pattern"],
            compare=values["compare"] or "patch",
        ))
    return tuple(parsed)


def _parse_provides(spec: Any, path: Path, mid: str) -> ModuleProvides:
    if not spec:
        return ModuleProvides()
    if not isinstance(spec, dict):
        raise ConfigError(f"{path}: module '{mid}' field 'provides' must be a map")
    unknown = sorted(set(spec) - set(_PROVIDES_KEYS))
    if unknown:
        raise ConfigError(f"{path}: module '{mid}' declares unknown provides {unknown}")
    hooks = _str_tuple(spec.get("runtime_hooks"), path, mid, "provides.runtime_hooks")
    bad_hooks = [h for h in hooks if h not in RUNTIME_HOOKS]
    if bad_hooks:
        raise ConfigError(f"{path}: module '{mid}' asks for unknown runtime hooks {bad_hooks}")
    shims_raw = spec.get("shims") or {}
    if not isinstance(shims_raw, dict):
        raise ConfigError(f"{path}: module '{mid}' field 'provides.shims' must be a map of name -> target")
    files_raw = spec.get("config_files") or {}
    if not isinstance(files_raw, dict):
        raise ConfigError(f"{path}: module '{mid}' field 'provides.config_files' must be a map of source -> destination")
    return ModuleProvides(
        shims=tuple((str(k), str(v)) for k, v in shims_raw.items()),
        systemd_units=_str_tuple(spec.get("systemd_units"), path, mid, "provides.systemd_units"),
        runtime_hooks=hooks,
        config_files=tuple((str(k), str(v)) for k, v in files_raw.items()),
        compose_file=str(spec.get("compose_file") or ""),
    )


def _parse_requires(spec: Any, path: Path, mid: str) -> ModuleRequires:
    if not spec:
        return ModuleRequires()
    if not isinstance(spec, dict):
        raise ConfigError(f"{path}: module '{mid}' field 'requires' must be a map")
    unknown = sorted(set(spec) - set(_REQUIRES_KEYS))
    if unknown:
        raise ConfigError(f"{path}: module '{mid}' declares unknown requirements {unknown}")
    gpu = spec.get("gpu_mb", 0) or 0
    if not isinstance(gpu, int) or gpu < 0:
        raise ConfigError(f"{path}: module '{mid}' field 'requires.gpu_mb' must be a non-negative integer")
    return ModuleRequires(
        binaries=_str_tuple(spec.get("binaries"), path, mid, "requires.binaries"),
        devices=_str_tuple(spec.get("devices"), path, mid, "requires.devices"),
        groups=_str_tuple(spec.get("groups"), path, mid, "requires.groups"),
        paths=_str_tuple(spec.get("paths"), path, mid, "requires.paths"),
        gpu_mb=gpu,
        setup=str(spec.get("setup") or ""),
    )


