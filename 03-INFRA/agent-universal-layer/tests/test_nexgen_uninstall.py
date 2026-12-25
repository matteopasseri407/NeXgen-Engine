"""`nexgen uninstall` leaves a home as the install found it, byte for byte.

A real install runs in a throwaway home against a copy of this checkout, for each profile, with stand-ins for the
CLIs, a guardrail declared in the Vault and, on MULTI, the recurring check written. The whole home is compared
before and after: a place the engine learns to write and uninstall does not know shows up here as a leftover.
Nothing can reach the real home: HOME, USERPROFILE and both AppData folders point into `tmp_path`, and the only
call made with host mutations allowed has its every external command replaced.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import uninstall  # noqa: E402
from nexgen_core.processes import no_window_kwargs  # noqa: E402
from nexgen_local import gate_startup  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
CLIS = ("claude", "codex", "opencode", "agy", "openclaw", "dsh")
PROFILES = {"MINIMAL": ["--local"], "MULTI": ["--memory", "server", "--server-url", "https://memory.example.invalid/mcp"]}
DESKTOP = "AppData/Roaming/Claude" if sys.platform == "win32" else ".config/Claude"


def _hook(command: str) -> dict:
    return {"hooks": [{"type": "command", "command": command}]}


#: What a person had configured in each CLI before meeting NeXgen: own keys, own comments, own layout.
OWN = {
    ".claude/CLAUDE.md": "# mine\n",
    ".claude/settings.json": json.dumps({"theme": "dark", "hooks": {"Stop": [_hook("mine")]}}, indent=4),
    ".claude.json": '{"mcpServers":{"mine":{"command":"mine"}},"numStartups":3}',
    ".claude/skills/mine/SKILL.md": "---\nname: mine\ndescription: mine\n---\n",
    ".codex/config.toml": '# my own settings\nmodel = "mine"  # keep\n\n[mcp_servers.mine]\ncommand = "mine"\n',
    ".codex/hooks.json": json.dumps({"hooks": {"Stop": [_hook("mine")]}}),
    ".codex/AGENTS.md": "my codex rules\n",
    ".config/opencode/opencode.jsonc": '{\n  // my own comment\n  "theme": "mine",\n  "mcp": {"servers": {"mine": {"type": "local", "command": ["mine"]}}}\n}\n',
    ".config/opencode/AGENTS.md": "my opencode rules\n",
    ".gemini/config/mcp_config.json": '{"mcpServers":{"mine":{"command":"mine"}}}',
    ".gemini/config/hooks.json": json.dumps({"mine": {"enabled": True}}),
    ".gemini/config/AGENTS.md": "my antigravity rules\n",
    ".openclaw/openclaw.json": '{"theme": "mine"}\n',
    f"{DESKTOP}/claude_desktop_config.json": '{"mcpServers":{"mine":{"command":"mine"}}}',
    ".local/state/another-program": "theirs\n",
    ".local/bin/my-tool": "#!/bin/sh\n",
}

#: Writes the recurring check as a real MULTI install does, with every external command replaced.
SCHEDULE = """
import subprocess, sys
from pathlib import Path
from nexgen_core import scheduler
scheduler._run_external = lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "")
scheduler._resolve_cmd = lambda *a: None
scheduler._delete_scheduled_task = lambda name: False
home, vault = Path(sys.argv[1]), Path(sys.argv[2])
scheduler.install_scheduler(home=home, engine_root=vault / "03-INFRA", vault_data=vault, vault=vault)
"""


def _stubs(folder: Path) -> None:
    folder.mkdir()
    for name in CLIS:
        if sys.platform == "win32":
            (folder / f"{name}.cmd").write_text("@echo off\n", encoding="utf-8")
        else:
            (folder / name).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            (folder / name).chmod(0o755)


def _snapshot(home: Path) -> dict[str, object]:
    """Every file of the home; the Vault, the temporary folder and Windows' own caches apart."""
    seen: dict[str, object] = {}
    for path in home.rglob("*"):
        name = path.relative_to(home).as_posix()
        if name.split("/")[0] in ("KnowledgeVault", "tmp") or name.startswith("AppData/Local/Microsoft") \
                or name == "AppData/Local" and all(p.name == "Microsoft" for p in path.iterdir()):  # Windows makes it
            continue
        seen[name] = "link" if path.is_symlink() else "folder" if path.is_dir() \
            else (stat.S_IMODE(path.stat().st_mode) if os.name != "nt" else 0, path.read_bytes())
    return seen


def _install(base: Path, profile: str, own: dict[str, str]):
    """A real install over `own`; returns (home, env, snapshot before)."""
    home, bin_dir = base / "home", base / "bin"
    vault = home / "KnowledgeVault"
    shutil.copytree(REPO, vault, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "node_modules"))
    permissions = vault / "03-INFRA" / "agent-universal-layer" / "permissions"
    (permissions / "hooks").mkdir(parents=True, exist_ok=True)
    (permissions / "hooks" / "guard.py").write_text("print('{}')\n", encoding="utf-8")
    (permissions / "manifest.yaml").write_text(
        "guardrail:\n" + "".join(f"  {cli}:\n    hook: hooks/guard.py\n" for cli in ("claude", "codex", "opencode", "antigravity")),
        encoding="utf-8")
    _stubs(bin_dir)
    (home / "AppData" / "Roaming").mkdir(parents=True)
    (home / ".gitconfig").write_text("[user]\n\tname = t\n\temail = t@example.com\n", encoding="utf-8")
    for name, text in own.items():
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        (home / name).write_bytes(text.encode("utf-8"))

    env = {key: value for key, value in os.environ.items()
           if not re.match(r"(CLAUDE|CODEX|OPENCODE|OPENCLAW|DSH|XDG|AGENT|NEXGEN|KNOWLEDGE|VAULT)", key)}
    env.update(HOME=str(home), USERPROFILE=str(home), APPDATA=str(home / "AppData" / "Roaming"),
               LOCALAPPDATA=str(home / "AppData" / "Local"), NEXGEN_DISABLE_HOST_MUTATIONS="1",
               GIT_CONFIG_GLOBAL=str(home / ".gitconfig"),
               AGENT_ENGINE_ROOT=str(vault / "03-INFRA"), PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=str(vault / "03-INFRA" / "scripts"),
               # The launcher takes `python` from PATH: it has to be the one that installed, which has the libraries.
               PATH=os.pathsep.join((str(bin_dir), str(Path(sys.executable).parent), os.environ["PATH"])))
    for command in (["git", "init", "-q", "-b", "main"], ["git", "add", "-A"], ["git", "commit", "-qm", "template"]):
        done = subprocess.run(command, cwd=vault, env=env, capture_output=True, text=True, **no_window_kwargs())
        assert done.returncode == 0, done.stderr[-2000:]
    before = _snapshot(home)
    _run(env, str(vault / "03-INFRA" / "scripts" / "nexgen_core" / "bootstrap.py"), "--yes", *PROFILES[profile],
         codes=(0, 1) if profile == "MULTI" else (0,))  # the example server does not answer
    assert f"`{profile}`" in (vault / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")
    if profile == "MULTI":
        real = {key: value for key, value in env.items() if key != "NEXGEN_DISABLE_HOST_MUTATIONS"}
        _run(real, "-c", SCHEDULE, str(home), str(vault))
    return home, env, before


def _run(env: dict, *args: str, codes: tuple[int, ...] = (0,)) -> str:
    done = subprocess.run([sys.executable, *args], env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600, check=False, stdin=subprocess.DEVNULL, **no_window_kwargs())
    assert done.returncode in codes, done.stdout[-3000:] + done.stderr[-3000:]
    return done.stdout


def _run_installed(home: Path, env: dict, *args: str) -> str:
    """The command as a person types it: through the launcher, which the uninstall deletes while it runs."""
    launcher = home / ".local" / "bin" / "nexgen"
    command = ["cmd.exe", "/d", "/c", f"{launcher}.cmd"] if sys.platform == "win32" else [str(launcher)]
    done = subprocess.run([*command, *args], env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600, check=False, stdin=subprocess.DEVNULL, **no_window_kwargs())
    assert done.returncode == 0 and not done.stderr, done.stdout[-3000:] + done.stderr[-3000:]
    assert not launcher.with_suffix(".cmd" if sys.platform == "win32" else "").exists()
    return done.stdout


def _difference(before: dict, after: dict) -> dict[str, str]:
    changed = {name: "changed" for name in before.keys() & after.keys() if before[name] != after[name]}
    return {**changed, **{n: "left behind" for n in after.keys() - before.keys()},
            **{n: "gone" for n in before.keys() - after.keys()}}


@pytest.mark.parametrize("profile,own", [("MINIMAL", OWN), ("MULTI", OWN), ("MULTI", {})],
                         ids=["minimal-configured", "multi-configured", "multi-bare"])
def test_uninstall_leaves_the_home_as_it_was_and_runs_twice(tmp_path, profile, own):
    home, env, before = _install(tmp_path, profile, own)
    vault = home / "KnowledgeVault"
    cli = str(vault / "03-INFRA" / "scripts" / "nexgen_core" / "cli" / "__init__.py")
    (vault / "01-NOTES" / "unsaved.md").write_text("not saved yet\n", encoding="utf-8")
    profile_note = (vault / "99-INDEX" / "USER-PROFILE.md").read_bytes()
    installed = _snapshot(home)
    assert len(installed) > len(before) + 50

    preview = _run(env, cli, "uninstall")
    assert _snapshot(home) == installed and "--yes" in preview

    said = _run_installed(home, env, "uninstall", "--yes")
    _run(env, cli, "uninstall", "--yes")

    assert _difference(before, _snapshot(home)) == {}
    assert (vault / "01-NOTES" / "unsaved.md").read_text(encoding="utf-8") == "not saved yet\n"
    assert (vault / "99-INDEX" / "USER-PROFILE.md").read_bytes() == profile_note
    assert "not committed" in said or "senza commit" in said


def test_an_interrupted_uninstall_is_finished_by_running_it_again(tmp_path, monkeypatch):
    home, env, before = _install(tmp_path, "MULTI", OWN)
    for key in set(os.environ) - set(env):
        monkeypatch.delenv(key)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    steps = {"left": 0}

    def interrupted(real):
        def act(removal, path, *args):
            if path.exists() or path.is_symlink():  # asking to remove what is already gone is not a step
                if not steps["left"]:
                    raise KeyboardInterrupt
                steps["left"] -= 1
            return real(removal, path, *args)
        return act

    for name in ("drop", "write"):
        monkeypatch.setattr(uninstall.Removal, name, interrupted(getattr(uninstall.Removal, name)))
    runs = 0
    while True:
        runs += 1
        steps["left"] = 9
        try:
            uninstall.run(home, apply=True)
            break
        except KeyboardInterrupt:
            assert runs < 200

    assert runs > 10
    assert _difference(before, _snapshot(home)) == {}


#: A Python with none of the engine's libraries, as a clean Ubuntu has: run the command line in it.
BARE = """
import runpy, sys
for name in ("yaml", "mcp", "filelock", "tomlkit", "anyio", "pydantic"):
    sys.modules[name] = None
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def _environment(home: Path) -> Path:
    folder = home / ".local" / "share" / "nexgen-engine"
    for name in ("runtime/.provisioned", "runtime/lib/one.py", "runtime/lib/two.py"):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text("x", encoding="utf-8")
    return folder


def test_an_uninstall_killed_while_removing_the_environment_is_finished_by_the_same_command(tmp_path, monkeypatch):
    _alone(monkeypatch)
    home = tmp_path / "home"
    folder = _environment(home)

    def killed(path):
        next(path.rglob("one.py")).unlink()
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(uninstall.worker_trace, "remove", killed)
        with pytest.raises(KeyboardInterrupt):
            uninstall.Removal(home, apply=True).engine_itself()

    assert not folder.exists()  # half an environment is never left where the launchers and the installer look
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AGENT", "XDG", "NEXGEN", "KNOWLEDGE"))}
    env.update(HOME=str(home), USERPROFILE=str(home), APPDATA=str(home / "roaming"), NEXGEN_DISABLE_HOST_MUTATIONS="1",
               PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")

    _run(env, "-c", BARE, str(SCRIPTS_DIR / "nexgen_core" / "cli" / "__init__.py"), "uninstall", "--yes")

    assert list((home / ".local").rglob("*")) == []


def test_an_environment_that_cannot_be_renamed_is_removed_where_it_is(tmp_path, monkeypatch):
    _alone(monkeypatch)
    folder = _environment(tmp_path / "home")
    real = os.replace

    def in_use(source, target):
        if Path(source) == folder:
            raise PermissionError("in use")
        real(source, target)

    monkeypatch.setattr(uninstall.os, "replace", in_use)

    uninstall.Removal(tmp_path / "home", apply=True).engine_itself()

    assert not folder.exists()


def test_a_safety_copy_holding_something_the_file_no_longer_has_stays(tmp_path):
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text('{"theme": "dark"}', encoding="utf-8")
    copy = settings.with_name("settings.json.pre-permissions-20260101-000000-1.bak")
    copy.write_text('{"theme": "dark", "mine": true}', encoding="utf-8")
    removal = uninstall.Removal(tmp_path, apply=True)

    removal.settle()

    assert copy.is_file() and any(copy.name in line for line in removal.kept)


def test_a_safety_copy_holding_an_entry_the_uninstall_takes_out_stays(tmp_path):
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text('{"theme": "dark", "extra": true}', encoding="utf-8")
    copy = settings.with_name("settings.json.pre-permissions-20260101-000000-1.bak")
    copy.write_text('{"extra": true}', encoding="utf-8")  # it was there before the engine's first change
    removal = uninstall.Removal(tmp_path, apply=True)
    removal.rewrite(settings, '{"theme": "dark"}', "entry removed")

    removal.settle()

    assert copy.is_file()


def test_a_broken_hook_list_is_left_and_named_without_stopping_the_uninstall(tmp_path):
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text("{ not json", encoding="utf-8")
    removal = uninstall.Removal(tmp_path, apply=True)

    removal.hook_entries()
    removal.settle()

    assert settings.read_text(encoding="utf-8") == "{ not json"
    assert any("settings.json" in line for line in removal.kept)


def test_a_linked_copy_of_the_antigravity_connectors_is_taken_away(tmp_path):
    main = tmp_path / ".gemini" / "config" / "mcp_config.json"
    copy = tmp_path / ".gemini" / "antigravity" / "mcp_config.json"
    main.parent.mkdir(parents=True)
    copy.parent.mkdir()
    main.write_text("{}", encoding="utf-8")
    copy.symlink_to(main)

    uninstall.Removal(tmp_path, apply=True).connectors()

    assert not copy.is_symlink() and main.is_file()


def test_files_an_update_set_aside_stay_and_are_named(tmp_path, monkeypatch):
    for name in ("AGENT_STATE_DIR", "XDG_STATE_HOME", "AGENT_VAULT_DATA", "KNOWLEDGE_VAULT_PATH", "NEXGEN_RUNTIME_DIR",
                 "XDG_DATA_HOME", "AGENT_ENGINE_ROOT"):
        monkeypatch.delenv(name, raising=False)
    state = tmp_path / ".local" / "state"
    for name in ("update-kept", "update-rescue", "update-side"):
        (state / name).mkdir(parents=True)
        (state / name / "note.md").write_text("mine", encoding="utf-8")
    removal = uninstall.Removal(tmp_path, apply=True)

    removal.engine_itself()

    assert [path.name for path in state.iterdir()] == ["update-kept"]
    assert any("update-kept" in line for line in removal.kept)


def _alone(monkeypatch) -> None:
    """In-process: nothing may point outside the temporary home."""
    for name in ("AGENT_STATE_DIR", "XDG_STATE_HOME", "AGENT_VAULT_DATA", "KNOWLEDGE_VAULT_PATH", "NEXGEN_RUNTIME_DIR",
                 "XDG_DATA_HOME", "AGENT_ENGINE_ROOT"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize("work,stays", [("none: a release on its tag", False), ("a commit never sent", True),
                                        ("a commit on a branch left behind", True), ("a stash", True)])
def test_the_installed_engine_stays_when_it_holds_work_that_exists_nowhere_else(tmp_path, monkeypatch, work, stays):
    _alone(monkeypatch)
    clone = tmp_path / ".nexgen-engine"

    def git(*args: str) -> None:
        named = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "-C", str(clone), *named, *args], check=True, capture_output=True, **no_window_kwargs())

    clone.mkdir()
    git("init", "-q", "-b", "main")
    (clone / "VERSION").write_text("1\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-qm", "release")
    git("tag", "v1")
    git("checkout", "-q", "v1")
    if work != "none: a release on its tag":
        if work == "a commit on a branch left behind":
            git("checkout", "-q", "-b", "mine")
        (clone / "VERSION").write_text("mine\n", encoding="utf-8")
        git("stash") if work == "a stash" else git("commit", "-qam", "mine")
        if work == "a commit on a branch left behind":
            git("checkout", "-q", "v1")
    removal = uninstall.Removal(tmp_path, apply=True)

    removal.engine_itself()

    assert clone.exists() is stays
    assert any(".nexgen-engine" in line for line in removal.kept) is stays


@pytest.mark.skipif(sys.platform != "win32", reason="junctions exist only on Windows")
@pytest.mark.parametrize("broken", [False, True], ids=["live", "broken"])
def test_a_windows_junction_is_taken_away_without_following_it(tmp_path, monkeypatch, broken):
    import _winapi

    _alone(monkeypatch)
    home, mine = tmp_path / "home", tmp_path / "mine"
    library = home / ".agents" / "skill-library" / "gone"
    mine.mkdir()
    (mine / "note.md").write_text("mine", encoding="utf-8")
    library.mkdir(parents=True)
    state, view = home / ".local" / "state" / "deps", home / ".claude" / "skills" / "gone"
    for target, junction in ((mine, state), (library, view)):
        junction.parent.mkdir(parents=True, exist_ok=True)
        _winapi.CreateJunction(str(target), str(junction))
    library.rmdir()  # a view left pointing at nothing, as an interrupted run leaves it
    if broken:
        shutil.move(mine, tmp_path / "moved")
        mine = tmp_path / "moved"
    if broken:  # also as Python 3.11 sees it, which has no `os.path.isjunction`
        monkeypatch.delattr(os.path, "isjunction", raising=False)
    removal = uninstall.Removal(home, apply=True)

    removal.skills()
    removal.engine_itself()

    assert not os.path.lexists(state) and not os.path.lexists(view)
    assert (mine / "note.md").read_text(encoding="utf-8") == "mine"


@pytest.mark.skipif(sys.platform != "win32", reason="junctions exist only on Windows")
def test_a_junction_of_the_person_emptied_by_the_uninstall_stays(tmp_path):
    import _winapi

    home, elsewhere = tmp_path / "home", tmp_path / "elsewhere"
    (home / ".claude").mkdir(parents=True)
    elsewhere.mkdir()
    (elsewhere / "engine-file").write_text("x", encoding="utf-8")
    _winapi.CreateJunction(str(elsewhere), str(home / ".claude" / "skills"))

    uninstall.Removal(home, apply=True).drop(home / ".claude" / "skills" / "engine-file")

    assert os.path.isjunction(home / ".claude" / "skills")


def test_a_script_the_person_changed_stays(tmp_path):
    hooks = tmp_path / "home" / ".claude"
    hooks.mkdir(parents=True)
    (hooks / "nexgen-save-reminder.mjs").write_text("// my version\n", encoding="utf-8")
    removal = uninstall.Removal(tmp_path / "home", apply=True)
    removal.hooks = REPO / "03-INFRA" / "agent-universal-layer" / "hooks"
    removal.ours = {p.read_bytes() for p in removal.hooks.iterdir()}

    removal.hook_files()

    assert (hooks / "nexgen-save-reminder.mjs").read_text(encoding="utf-8") == "// my version\n"
    assert any("nexgen-save-reminder.mjs" in line for line in removal.kept)


class FakeSystem:
    """Task Scheduler and systemctl in memory: `tasks` maps a task name to the command its XML shows."""

    def __init__(self, tasks: dict[str, str], refused: tuple[str, ...] = ()) -> None:
        self.tasks, self.refused, self.calls = dict(tasks), refused, []

    def run(self, args, **_) -> subprocess.CompletedProcess:
        self.calls.append(list(args))
        name = args[3] if args[0] == "schtasks.exe" else ""
        if args[0] != "schtasks.exe":
            return subprocess.CompletedProcess(args, 0, "", "")
        if name not in self.tasks or args[1] == "/Delete" and name in self.refused:
            return subprocess.CompletedProcess(args, 1, "", "refused")
        xml = f"<Command>{self.tasks[name]}</Command>"
        if args[1] == "/Delete":
            del self.tasks[name]
        return subprocess.CompletedProcess(args, 0, xml, "")


def _scheduled_home(tmp_path, monkeypatch, refused: tuple[str, ...] = ()):
    """A home with everything any engine version ever set to start by itself."""
    home = tmp_path / "home"
    state, units = home / ".local" / "state", home / ".config" / "systemd" / "user"
    roaming = home / "AppData" / "Roaming"
    startup = roaming / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    guard = 'processEnv("AGENT_ENGINE_ROOT") = "x"\nshell.Run(script & " guard")\n'
    planted = {startup / "KnowledgeVault Agent Sync.vbs": guard,
               startup / "KnowledgeVault Agent Sync.vbs.1.bak": guard,
               startup / "NeXgen Local Gate.vbs": gate_startup.startup_script("nexgen"),
               startup / "NeXgen Update Check.vbs": "update-notifier",
               home / ".config" / "autostart" / "nexgen-update-check.desktop": "Exec=nexgen tool update-notifier",
               state / "start-agent-nightly-hidden.vbs": "KnowledgeVault Agent Nightly",
               state / "nexgen-update-check-hidden.vbs": "update-notifier"}
    for name in ("agent-sync.service", "agent-sync.timer", "agent-heartbeat.service", "agent-heartbeat.timer",
                 "agent-alert@.service", "nexgen-nightly.service", "nexgen-nightly.timer"):
        planted[units / name] = "[Unit]\n"
    planted[units / "nexgen-update-check.timer"] = "Description=NeXgen Update Check"
    planted[units / "timers.target.wants" / "agent-sync.timer"] = "[Unit]\n"
    for path, text in planted.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    hidden = f'wscript.exe "{state / "start-agent-sync-hidden.vbs"}"'
    fake = FakeSystem({"KnowledgeVault Agent Sync": hidden, "KnowledgeVault Agent Sync Logon": hidden,
                       "KnowledgeVault Agent Heartbeat": f'"{state / "beat.cmd"}"',  # an old visible form
                       "KnowledgeVault Agent Nightly": hidden, "NeXgen Engine Update Check": hidden,
                       "NeXgen Agent Chrome": "chrome.exe"}, refused)
    for name in ("AGENT_STATE_DIR", "AGENT_VAULT_DATA", "KNOWLEDGE_VAULT_PATH", "AGENT_ENGINE_ROOT",
                 "NEXGEN_RUNTIME_DIR", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)  # this runs in-process: nothing may point outside `home`
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(uninstall.scheduler, "host_mutations_disabled", lambda: False)
    monkeypatch.setattr(uninstall.scheduler, "_run_external", fake.run)
    monkeypatch.setattr(uninstall.scheduler, "_resolve_cmd", lambda name: name)
    return home, fake, list(planted)


def test_no_scheduled_task_and_no_sign_in_entry_of_the_engine_remains(tmp_path, monkeypatch):
    home, fake, planted = _scheduled_home(tmp_path, monkeypatch)

    preview = uninstall.Removal(home, apply=False)
    preview.schedule()
    assert len(fake.tasks) == 6 and all(any(name in line for line in preview.done) for name in fake.tasks)

    removal = uninstall.Removal(home, apply=True)
    removal.schedule()
    removal.engine_itself()  # the wrappers the tasks started go with the state files

    assert fake.tasks == {}
    assert [path for path in planted if path.exists()] == []
    disabled = [word for call in fake.calls if "disable" in call for word in call]
    assert {"agent-sync.timer", "agent-heartbeat.timer", "nexgen-update-check.timer"} <= set(disabled)


def test_another_homes_task_stays_and_a_refused_one_is_named_with_its_command(tmp_path, monkeypatch):
    home, fake, _ = _scheduled_home(tmp_path, monkeypatch, refused=("KnowledgeVault Agent Sync Logon",))
    fake.tasks["KnowledgeVault Agent Sync"] = 'wscript.exe "C:/elsewhere/state/start-agent-sync-hidden.vbs"'
    wrapper = home / ".local" / "state" / "start-agent-sync-hidden.vbs"
    wrapper.write_text("guard", encoding="utf-8")
    removal = uninstall.Removal(home, apply=True)

    removal.schedule()
    removal.engine_itself()

    assert set(fake.tasks) == {"KnowledgeVault Agent Sync", "KnowledgeVault Agent Sync Logon"}
    assert any("/Delete /TN" in line for line in removal.kept)
    assert wrapper.is_file()  # the task that stayed still finds its script: no error box at sign-in


def test_every_name_the_engine_puts_in_the_state_folder_is_removed():
    """A new `state_dir / name` anywhere in the engine must be added to the uninstall's list."""
    listed = {name.split("/")[0] for name in (*uninstall.STATE_NAMES, *uninstall.STATE_KEPT)}
    listed |= {"workspace", ".nexgen-install.json"}  # OpenClaw's own state folder, and a file inside plugins/claude
    sources = list((SCRIPTS_DIR / "nexgen_core").rglob("*.py"))
    constants: dict[str, set[str]] = {}
    for source in sources:
        for name, value in re.findall(r'^([A-Z_]{3,}) = "([^"]+)"', source.read_text(encoding="utf-8"), re.MULTILINE):
            constants.setdefault(name, set()).add(value)
    missing = []
    for source in sources:
        for literal, constant in re.findall(r"state_dir(?:\([^()]*\))?\)?\s*/\s*(?:\"([^\"]+)\"|([A-Z_]{3,}))",
                                            source.read_text(encoding="utf-8")):
            own = re.findall(rf'^{constant or "-"} = "([^"]+)"', source.read_text(encoding="utf-8"), re.MULTILINE)
            for value in [literal] if literal else own or constants.get(constant, {constant}):
                if value not in listed:
                    missing.append(f"{source.name}: {value}")
    assert missing == []


@pytest.mark.parametrize("added", [{}, {"theme": "dark"}], ids=["untouched", "with-a-line-of-theirs"])
def test_a_claude_settings_file_the_engine_created_goes_unless_the_person_wrote_in_it(tmp_path, monkeypatch, added):
    from nexgen_core.runtimes.claude import ClaudeRuntime
    from nexgen_core.save_reminders import ReminderSettings

    _alone(monkeypatch)
    monkeypatch.setenv("AGENT_ENGINE_ROOT", str(REPO / "03-INFRA"))
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr("nexgen_core.runtimes.claude.shutil.which", lambda name: f"/fake/{name}")
    settings = tmp_path / ".claude" / "settings.json"
    ClaudeRuntime().install_save_reminders(tmp_path, REPO / "03-INFRA" / "agent-universal-layer" / "hooks",
                                           ReminderSettings())
    settings.write_text(json.dumps({**added, **json.loads(settings.read_text(encoding="utf-8"))}), encoding="utf-8")
    removal = uninstall.Removal(tmp_path, apply=True)

    removal.hook_entries()
    removal.settle()

    assert (json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}) == added
    assert settings.exists() is bool(added)
