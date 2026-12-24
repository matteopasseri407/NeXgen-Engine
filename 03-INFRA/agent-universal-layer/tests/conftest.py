"""Shared test fixtures and isolation from inherited runtime paths.

The sandbox fixture copies synthetic engine/Vault data under a temporary
home. Every test starts without the host's config/state overrides; tests
that exercise an override set their own temporary value explicitly.
"""
from __future__ import annotations

import fnmatch
import hashlib
import importlib.util
import os
import shutil
import site
import stat
import subprocess
import sys
import tempfile
import uuid
import warnings
from dataclasses import dataclass
from pathlib import Path

import pytest

import hidden_consoles

pytest_plugins = ["discipline_repo"]

hidden_consoles.install()

TESTS_DIR = Path(__file__).resolve().parent
FIXTURES = TESTS_DIR / "fixtures"
REAL_UL = TESTS_DIR.parent                      # .../agent-universal-layer (real source)
REAL_VAULT = REAL_UL.parent.parent               # KnowledgeVault (real root)
REAL_SCRIPTS = REAL_VAULT / "03-INFRA" / "scripts"
if str(REAL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(REAL_SCRIPTS))

from nexgen_core import heavy_slots, process_table, scratch  # noqa: E402 - the engine has to be importable before its tests run

#: pytest's temporary trees move outside the home on Windows, before the first
#: `tmp_path` exists. The gateway watches the home with one recursive handle, and
#: the thousands of files a suite creates there are the storm it cannot fold.
scratch.apply_to_pytest()

#: A child started under a fake home must still import what the suite imports. With packages
#: installed by `pip --user` the interpreter finds them through the home, so name the base here.
#: A test that builds a child's environment from nothing has to pass this variable on.
os.environ.setdefault("PYTHONUSERBASE", site.getuserbase())

#: This computer's seats for heavy runs, resolved before any test redirects the home.
SLOT_DIR = heavy_slots.slot_dir()
_SLOT = pytest.StashKey[object]()


#: The temporary folder as this machine gave it, before the suite moves its own inside pytest's.
HOST_TEMP = {name: os.environ.get(name) for name in scratch.TEMP_VARIABLES}


#: What a real CLI started by a test unpacks for itself, and the grooming logs the engine keeps on purpose
#: (`groom.KEPT_LOGS`): they go with the run, they are not the test's to remove.
TOOL_CACHES = (".bun-*", "opencode", "node-compile-cache", "vault-groom-*.log")


def forget_dead_runs(root: Path) -> None:
    """Unlock the folders of killed runs, so that pytest removes them now and not after three days."""
    try:
        alive = {entry.pid for entry in process_table.running()}
    except process_table.Unreadable:  # nexgen: allow reason="unproven dead means the folder waits for pytest's own expiry"
        return
    for lock in root.glob("pytest-*/.lock"):
        try:
            if int(lock.read_text()) not in alive:
                lock.unlink()
        except (OSError, ValueError):  # nexgen: allow reason="another run removed it, or it is still being written"
            continue


@pytest.fixture(scope="session", autouse=True)
def nothing_left_in_temp(tmp_path_factory):
    """Every temporary file of the run goes to one folder, which has to be empty when the run ends."""
    own = tmp_path_factory.mktemp("system-temp")
    with pytest.MonkeyPatch.context() as patch:
        for name in scratch.TEMP_VARIABLES:
            patch.setenv(name, str(own))
        patch.setattr(tempfile, "tempdir", None)
        yield own
    left = sorted(entry.name for entry in own.iterdir()
                  if not any(fnmatch.fnmatch(entry.name, cache) for cache in TOOL_CACHES))
    assert not left, f"the tests left these in the temporary folder: {left[:20]}"


# A run inside an Orca worker must not have the hooks under test treat it as one.
os.environ.pop("ORCA_TERMINAL_HANDLE", None)


def pytest_sessionstart(session: pytest.Session) -> None:
    """One seat per run: the xdist controller takes it, its workers and a collect-only run do not."""
    config = session.config
    if hasattr(config, "workerinput") or config.option.collectonly:
        return
    temproot = Path(os.environ.get(scratch.PYTEST_TEMPROOT_VAR) or tempfile.gettempdir())
    forget_dead_runs(temproot / f"pytest-of-{scratch.user_tag()}")
    reporter = config.pluginmanager.get_plugin("terminalreporter")

    def say(line: str) -> None:
        if reporter is None:
            print(line, file=sys.__stderr__, flush=True)
            return
        reporter.write_line(line)
        reporter._tw.flush()  # noqa: SLF001 - a piped run must show the line while it waits

    config.stash[_SLOT] = heavy_slots.take_slot(SLOT_DIR, say)


def pytest_unconfigure(config: pytest.Config) -> None:
    heavy_slots.release_slot(config.stash.get(_SLOT, None))

SENTINEL_NAME = ".b1-sandbox-sentinel"


class _OsNamed:
    """The real `os` module seen through one module, with only `name` changed."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __getattr__(self, attr: str):
        return getattr(os, attr)


@pytest.fixture
def pretend_os(monkeypatch):
    """`pretend_os(module, "nt")`: that module, and only it, believes it runs on Windows.

    Setting `module.os.name` changes the one shared `os` module for the whole
    interpreter: pathlib, subprocess and a parallel worker's own channel then
    take the Windows branch on Linux, and the worker crashes.
    """
    def apply(module, name: str = "nt") -> None:
        monkeypatch.setattr(module, "os", _OsNamed(name))
    return apply


@pytest.fixture
def opencode_dialect(monkeypatch):
    """`opencode_dialect("2.2.0")`: make the engine see a CLI that speaks that dialect.

    The writer emits ordered `permissions` (V2) only for a binary reporting 2.x and
    treats anything else as V1, which is the deliberate default. A test that proves
    the V2 writer therefore has to declare it, or it proves whatever the machine
    running the suite happens to have on PATH. `installed_major` is the one place
    both `supports_v2` and the doctor resolve at call time, so patching it pins the
    dialect without a child process or a shell script that Windows cannot start.
    """
    from nexgen_core import opencode_compat

    def pin(version: str | None) -> None:
        major = int(version.split(".")[0]) if version else None
        monkeypatch.setattr(opencode_compat, "installed_major", lambda: major)
        opencode_compat._probe.cache_clear()  # noqa: SLF001 - no cached answer may outlive the pin

    yield pin
    opencode_compat._probe.cache_clear()  # noqa: SLF001


@pytest.fixture(autouse=True)
def isolated_runtime_overrides(monkeypatch, tmp_path_factory):
    """No inherited override may redirect a fixture's writes to the host."""
    for key in (
        "XDG_CONFIG_HOME", "XDG_STATE_HOME", "CODEX_HOME", "NEXGEN_HOME",
        "CLAUDE_CONFIG_DIR", "OPENCODE_CONFIG_DIR", "DSH_HOME", "ANTIGRAVITY_HOME",
        "OPENCLAW_CONFIG_PATH", "OPENCLAW_STATE_DIR",
        "AGENT_STATE_DIR", "AGENT_VAULT_DATA", "AGENT_ENGINE_ROOT",
        "KNOWLEDGE_VAULT_PATH", "AGENT_SYNC_LOCK_FILE", "APPDATA", "LOCALAPPDATA",
        # A maintainer's own vault remote won over the remotes.yaml a fixture wrote.
        "KNOWLEDGE_VAULT_REMOTE", "ORACLE_SSH_HOST",
        # A git hook exports GIT_DIR (a push from a linked worktree points it at
        # that worktree): without clearing it, a test's `git -C <tmp> config`
        # rewrites the real repository instead of its own scratch copy.
        "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
        "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX",
    ):
        monkeypatch.delenv(key, raising=False)
    # The gate remembers green proofs in the user's state folder, and two fixture
    # repositories with the same content ask the same question: each test gets its own.
    monkeypatch.delenv("NEXGEN_GATE_MEMORY", raising=False)
    monkeypatch.setenv("NEXGEN_GATE_MEMORY_DIR", str(tmp_path_factory.getbasetemp() / f"gate-memory-{uuid.uuid4().hex}"))
    # The suite runs against git as CI has it: no global or system config. A
    # maintainer's `commit.gpgsign = true` made every fixture commit try to sign
    # with a key the fixture's throwaway keyring does not have, and failed only
    # on the machines that release.
    empty_config = tmp_path_factory.getbasetemp() / "empty-gitconfig"
    if not empty_config.exists():
        empty_config.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    # Safe by default. Only tests built around a sandbox used to set this, so any
    # other test that ran the scheduler phase (a guard cycle with a tmp home, for
    # instance) reached the real `systemctl --user` of whoever ran the suite. A test
    # that really wants host mutations has to ask for them.
    monkeypatch.setenv("NEXGEN_DISABLE_HOST_MUTATIONS", "1")
    # The suite reads the engine's English: a maintainer's Italian system language must not decide what a test sees.
    # A test about another language says so itself (`i18n.set_language`, or its own NEXGEN_LANG).
    monkeypatch.setenv("NEXGEN_LANG", "en")
    # The engine remembers the language it detected, and a module that builds the parser while it is collected
    # detects it before the line above: forget it, so every test reads the variable.
    from nexgen_core import i18n

    monkeypatch.setattr(i18n, "_language", None)


@dataclass
class Sandbox:
    home: Path

    @property
    def vault(self) -> Path:
        return self.home / "KnowledgeVault"

    @property
    def ul(self) -> Path:
        return self.vault / "03-INFRA" / "agent-universal-layer"

    @property
    def scripts_dir(self) -> Path:
        return self.vault / "03-INFRA" / "scripts"

    @property
    def mcp_dir(self) -> Path:
        return self.ul / "mcp"

    @property
    def skills_dir(self) -> Path:
        return self.ul / "skills"

    @property
    def active_skills(self) -> Path:
        return self.home / ".agents" / "skills"

    @property
    def skill_library(self) -> Path:
        return self.home / ".agents" / "skill-library"

    @property
    def bin_stubs(self) -> Path:
        return self.home / "bin-stubs"

    def assert_is_sandbox(self) -> None:
        sentinel = self.home / SENTINEL_NAME
        if not sentinel.is_file():
            raise RuntimeError(
                f"REFUSED: {self.home} is not a test sandbox (missing {SENTINEL_NAME}). "
                "NEVER run real scripts against a HOME that isn't verifiably a sandbox."
            )

    def env(self, **extra) -> dict:
        self.assert_is_sandbox()
        e = dict(os.environ)
        e["HOME"] = str(self.home)
        e["USERPROFILE"] = str(self.home)
        e["KNOWLEDGE_VAULT_PATH"] = str(self.vault)
        # A maintainer shell may point at a separate consumer-engine clone.
        # Tests must never inherit that real host path into their sandbox.
        e.pop("AGENT_ENGINE_ROOT", None)
        e.pop("AGENT_VAULT_DATA", None)
        e.pop("DSH_HOME", None)
        if os.name == "nt":
            e["APPDATA"] = str(self.home / "AppData" / "Roaming")
            e["LOCALAPPDATA"] = str(self.home / "AppData" / "Local")
        # Most provisioning tests exercise local mutations, not Git transport.
        # Keep their pull state explicitly healthy and offline from real remotes.
        # Tests for remote failures override this value deliberately.
        e["KNOWLEDGE_VAULT_REMOTE"] = "local"
        # HOME/USERPROFILE redirects files but not HKCU or Task Scheduler.
        # Full guard/apply subprocess tests must never mutate the host that is
        # running pytest, especially when the test runs on real Windows
        # rather than a simulated environment.
        e["NEXGEN_DISABLE_HOST_MUTATIONS"] = "1"
        # Manual apply now performs a strict readiness classification. Keep
        # sandbox smoke tests deterministic and prevent a real host CLI from
        # being invoked through an inherited PATH.
        e["AGENT_READY_TIMEOUT_SECONDS"] = "2"
        e["PATH"] = f"{self.bin_stubs}{os.pathsep}{e.get('PATH', '')}"
        for key in (
            "VAULT_ALERT_WEBHOOK",
            "N8N_TELEGRAM_CRED_ID",
            "REMOTE_ALIAS",
        ):
            e.pop(key, None)
        e.update(extra)
        return e

    def tree_snapshot(self, *, exclude_names: frozenset[str] = frozenset()) -> dict:
        """Hash of every file/symlink under HOME, for idempotence comparisons.
        Excludes by name (e.g. the log file, which always changes) not by
        path, so the exclusion stays valid regardless of the sub-directory."""
        out = {}
        for p in sorted(self.home.rglob("*")):
            if p.name in exclude_names:
                continue
            rel = str(p.relative_to(self.home))
            if p.is_symlink():
                out[rel] = ("symlink", os.readlink(p))
            elif p.is_file():
                out[rel] = ("file", hashlib.sha256(p.read_bytes()).hexdigest())
            elif p.is_dir():
                out[rel] = ("dir", None)
        return out


def rmtree_force(path: Path) -> None:
    """Delete a tree that may contain read-only files.

    Git marks everything under a repository's `objects/` read-only, and on
    Windows a read-only file cannot be unlinked: a plain shutil.rmtree over a
    repository raises PermissionError there while succeeding on Linux. Any
    test that deletes a git directory to simulate a vanished remote hits this,
    and hits it only in CI. Clear the bit on the way down, then delete."""
    for child in path.rglob("*"):
        try:
            child.chmod(child.stat().st_mode | stat.S_IWRITE)
        except OSError:
            pass
    shutil.rmtree(path)


def _make_bin_stubs(sandbox: Sandbox) -> None:
    """Neutralizes systemctl and notify-send for the tests:
    - systemctl: to avoid daemon-reload hitting the REAL systemd
    - notify-send: to avoid real desktop notifications when the
      _send_healthcheck step (agent_sync.py) runs in the sandbox, fails
      (expected) and tries to alert."""
    sandbox.bin_stubs.mkdir(parents=True, exist_ok=True)
    for cmd in ("systemctl", "notify-send"):
        stub = sandbox.bin_stubs / cmd
        stub.write_text("#!/bin/sh\nexit 0\n")
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)


def install_engine_layer(home: Path) -> Path:
    """Write the minimal engine layer a guard cycle reads at its default path.

    The modules phase fails closed when the catalog is missing (a broken
    install must never pass as a silent no-op), so a test that runs a real
    cycle gives the fake machine a layer: an empty catalog declares nothing,
    which is what these sandboxes want.
    """
    layer = home / ".nexgen-engine" / "03-INFRA" / "agent-universal-layer" / "modules"
    layer.mkdir(parents=True, exist_ok=True)
    (layer / "modules.yaml").write_text("schema_version: 1\nmodules: {}\n", encoding="utf-8")
    return layer


def _copy_engine_scripts(sandbox: Sandbox) -> None:
    sandbox.mcp_dir.mkdir(parents=True, exist_ok=True)
    sandbox.scripts_dir.mkdir(parents=True, exist_ok=True)
    sandbox.skills_dir.mkdir(parents=True, exist_ok=True)
    (sandbox.ul / "instructions").mkdir(parents=True, exist_ok=True)
    (sandbox.ul / "hooks").mkdir(parents=True, exist_ok=True)

    shutil.copy2(REAL_UL / "mcp" / "render.py", sandbox.mcp_dir / "render.py")
    for name in (
        "agent-sync.sh", "agent-sync.ps1", "agent_sync.py", "agent-skill.py", "skills-sync.py",
        "check_required_rules.py",
        "agent-doctor.sh", "agent-doctor.ps1",
        "vault-push.sh", "vault-push.ps1", "vault-groom.sh", "vault-groom.ps1",
        "vault_groom_audit.py", "agent-now.sh", "agent-now.ps1", "agent-open-folder.sh", "agent-open-folder.ps1",
        "nexgen-update.sh", "nexgen-update.ps1",
    ):
        src = REAL_SCRIPTS / name
        if src.is_file():
            dst = sandbox.scripts_dir / name
            shutil.copy2(src, dst)
            dst.chmod(dst.stat().st_mode | stat.S_IEXEC)

    if (REAL_SCRIPTS / "nexgen_core").is_dir():
        shutil.copytree(REAL_SCRIPTS / "nexgen_core", sandbox.scripts_dir / "nexgen_core", dirs_exist_ok=True)

    shutil.copy2(FIXTURES / "manifest.yaml", sandbox.mcp_dir / "manifest.yaml")
    shutil.copy2(FIXTURES / "AGENTS.md", sandbox.ul / "instructions" / "AGENTS.md")
    # The real hook files, not frozen copies: the three that used to live in fixtures/ had drifted
    # from the files they stood for, so the sandbox cycle never ran the adapters that ship.
    shutil.copytree(REAL_UL / "hooks", sandbox.ul / "hooks", dirs_exist_ok=True)
    shutil.copy2(FIXTURES / "skills.manifest.yaml", sandbox.skills_dir / "skills.manifest.yaml")
    for skill_dir in (FIXTURES / "skills").iterdir():
        if skill_dir.is_dir():
            shutil.copytree(skill_dir, sandbox.skills_dir / skill_dir.name)


@pytest.fixture
def sandbox(tmp_path, monkeypatch) -> Sandbox:
    """'Bare' sandbox: engine + fixtures copied, NO live-config, NO
    pre-created runtime skill. Individual tests add only what they need."""
    home = tmp_path / "home"
    home.mkdir()
    (home / SENTINEL_NAME).write_text(
        "B1 test sandbox — if you're seeing this file in a real HOME, something went wrong.\n"
    )
    sb = Sandbox(home)
    _copy_engine_scripts(sb)
    _make_bin_stubs(sb)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    if os.name == "nt":
        monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
        monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.setenv("KNOWLEDGE_VAULT_PATH", str(sb.vault))
    monkeypatch.setenv("NEXGEN_DISABLE_HOST_MUTATIONS", "1")
    monkeypatch.delenv("AGENT_ENGINE_ROOT", raising=False)
    monkeypatch.delenv("AGENT_VAULT_DATA", raising=False)
    return sb


def load_render_module(sandbox: Sandbox):
    """Imports render.py as a fresh Python module (one module copy per
    test, so one test's monkeypatches don't contaminate another's) and
    points it at the sandbox: HOME and MANIFEST become the sandbox's own."""
    spec = importlib.util.spec_from_file_location(
        f"render_under_test_{id(sandbox)}", sandbox.mcp_dir / "render.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.HOME = sandbox.home
    mod.MANIFEST = sandbox.mcp_dir / "manifest.yaml"
    return mod


def load_skills_sync_module(sandbox: Sandbox):
    """Same for skills-sync.py: HOME, LIBRARY, RUNTIME, UL, MANIFEST pointed at
    the sandbox (skills-sync derives these paths from HOME and __file__,
    not from env)."""
    spec = importlib.util.spec_from_file_location(
        f"skills_sync_under_test_{id(sandbox)}", sandbox.scripts_dir / "skills-sync.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.HOME = sandbox.home
    mod.UL = sandbox.ul
    mod.MANIFEST = sandbox.skills_dir / "skills.manifest.yaml"
    mod.LIBRARY = sandbox.skill_library
    mod.ACTIVE = sandbox.active_skills
    mod.LEGACY = sandbox.skill_library / "legacy"
    mod.RUNTIME = {
        "claude": sandbox.home / ".claude" / "skills",
        "codex": sandbox.home / ".codex" / "skills",
        "antigravity": sandbox.home / ".gemini" / "antigravity-cli" / "skills",
    }
    return mod


def load_agent_sync_module(sandbox: Sandbox):
    spec = importlib.util.spec_from_file_location(
        f"agent_sync_under_test_{id(sandbox)}", sandbox.scripts_dir / "agent_sync.py"
    )
    mod = importlib.util.module_from_spec(spec)
    # Dataclasses with postponed annotations resolve their module through
    # sys.modules while the class decorator runs. A normal import registers
    # this automatically; the fixture's manual import must do the same.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def run_agent_sync(sandbox: Sandbox, mode: str = "apply", timeout: int = 60) -> subprocess.CompletedProcess:
    """Drives the sandbox engine through its tree entry: since v2.3.0 no
    transitional twin exists any more, so the helpers invoke
    `cli/__init__.py` with the same verbs the deleted wrappers forwarded."""
    sandbox.assert_is_sandbox()
    return subprocess.run(
        [sys.executable, str(sandbox.scripts_dir / "nexgen_core" / "cli" / "__init__.py"), mode],
        env=sandbox.env(),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def run_agent_sync_python(sandbox: Sandbox, mode: str = "apply", timeout: int = 60) -> subprocess.CompletedProcess:
    sandbox.assert_is_sandbox()
    return subprocess.run(
        [sys.executable, str(sandbox.scripts_dir / "agent_sync.py"), mode],
        env=sandbox.env(),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def run_agent_doctor(sandbox: Sandbox, *args: str, timeout: int = 60,
                     verbose: bool = True) -> subprocess.CompletedProcess:
    """`verbose=True` by default because these tests inspect individual check
    lines, and the doctor's DEFAULT report deliberately prints only what needs
    attention. A test about that default passes verbose=False."""
    sandbox.assert_is_sandbox()
    if verbose and "--verbose" not in args and "--summary" not in args:
        args = ("--verbose", *args)
    return subprocess.run(
        [sys.executable, str(sandbox.scripts_dir / "nexgen_core" / "cli" / "__init__.py"),
         "doctor", *args],
        env=sandbox.env(),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


# --- gate anti-fuga sulle fixture -------------------------------------------
#
# Viveva in tests/run.sh e nel suo gemello tests/run.ps1, due lanciatori che il
# loro stesso commento dichiarava non canonici ("il runner vero è
# `python -m pytest`") e che erano già in deriva fra loro: uno avvisava quando
# saltava il controllo, l'altro lo saltava in silenzio.
#
# Vivendo qui, il controllo parte con `pytest` e basta, su ogni piattaforma,
# senza un lanciatore da tenere in passo.

def _leak_scan_paths() -> tuple[Path, Path, Path] | None:
    here = Path(__file__).resolve().parent
    scanner = here.parent / "leak-scan" / "leak_scan.py"
    config = here.parent / "leak-scan" / "gitleaks.toml"
    fixtures = here / "fixtures"
    if scanner.is_file() and config.is_file() and fixtures.is_dir():
        return scanner, config, fixtures
    return None


#: The real scanner, resolved before any fixture can put a test double on PATH.
REAL_GITLEAKS = shutil.which("gitleaks")

#: A stand-in used only where the real binary is absent: it applies the engine's own rules (the
#: `--config` it is handed) to the text on stdin, which is what the engine's gates scan, and
#: answers "nothing found" for the git and directory lanes. `fixtures_carry_no_leaks` reads
#: REAL_GITLEAKS and never sees this, so a machine without the binary still cannot claim its
#: fixtures were scanned.
TEST_SCANNER = '''\
"""A test double for gitleaks: the engine's rules, applied to the text on stdin."""
import json, math, re, sys, tomllib

args = sys.argv[1:]
if not args or args[0] != "stdin":
    print("[]")
    raise SystemExit(0)
config = tomllib.loads(open(args[args.index("--config") + 1], encoding="utf-8").read())
text = sys.stdin.read()


def entropy(value):
    if not value:
        return 0.0
    return -sum(value.count(c) / len(value) * math.log2(value.count(c) / len(value)) for c in set(value))


def allowed(secret):
    for entry in config.get("allowlists", []):
        if entry.get("paths") or entry.get("commits"):
            continue
        if any(re.search(pattern, secret) for pattern in entry.get("regexes", [])):
            return True
    return False


findings = []
for rule in config.get("rules", []):
    if "regex" not in rule:
        continue
    group = int(rule.get("secretGroup") or 0)
    threshold = float(rule.get("entropy") or 0.0)
    pattern = re.compile(rule["regex"])
    for line_number, line in enumerate(text.splitlines(), 1):
        for match in pattern.finditer(line):
            secret = match.group(group) if group else match.group(0)
            if threshold and entropy(secret) <= threshold:
                continue
            if allowed(secret):
                continue
            findings.append({"RuleID": rule["id"], "Description": rule.get("description", ""),
                             "File": "", "StartLine": line_number, "EndLine": line_number,
                             "StartColumn": match.start() + 1, "EndColumn": match.end(),
                             "Match": match.group(0), "Secret": secret})
print(json.dumps(findings))
'''


@pytest.fixture(scope="session", autouse=True)
def a_scanner_for_the_in_process_gates(tmp_path_factory) -> None:
    """Keep the suite runnable on a machine where gitleaks is not installed.

    The engine's gates scan with gitleaks, an external binary, so without it every test that
    goes through the engine's gates would abort with the install message. The
    double applies the shipped rules to the text those gates scan, which is the behaviour the
    tests are about; the repository tree and git lanes report nothing, and
    `fixtures_carry_no_leaks` refuses to use it.
    """
    if REAL_GITLEAKS is not None:
        return
    home = tmp_path_factory.mktemp("fake-gitleaks")
    script = home / "test_scanner.py"
    script.write_text(TEST_SCANNER, encoding="utf-8")
    if os.name == "nt":
        shim = home / "gitleaks.bat"
        shim.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        shim = home / "gitleaks"
        shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        shim.chmod(0o755)
    os.environ["PATH"] = str(home) + os.pathsep + os.environ.get("PATH", "")


@pytest.fixture(scope="session", autouse=True)
def fixtures_carry_no_leaks() -> None:
    """Le fixture non devono contenere niente che non possa stare in pubblico.

    È bloccante: una fixture che porta un segreto lo porta in ogni clone.
    Lo scanner è gitleaks, un binario esterno: senza di lui il controllo non gira e lo dice,
    invece di far saltare ogni test della suite.
    """
    paths = _leak_scan_paths()
    if paths is None:
        pytest.skip("leak-scan non presente in questo albero")
    scanner, config, fixtures = paths
    if REAL_GITLEAKS is None:
        warnings.warn("gitleaks non installato: le fixture non sono state scansionate", stacklevel=1)
        return
    res = subprocess.run(
        [sys.executable, str(scanner), "--config", str(config), "--tree", str(fixtures)],
        capture_output=True, text=True, check=False, timeout=120,
    )
    if res.returncode != 0:
        pytest.fail(f"Le fixture contengono una fuga:\n{res.stdout}\n{res.stderr}")
