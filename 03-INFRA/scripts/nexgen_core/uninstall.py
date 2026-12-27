# nexgen: one-job reason="take back from this computer what the engine wrote on it, and nothing else"
"""`nexgen uninstall`: preview what the engine put here, then with `--yes` remove it.

Nothing is listed from memory of an install: each thing is recognised by what its owner writes. Launchers carry
a header, hook files are copies of the engine's own, MCP names are in the renderer's memory, skill views are links
into the library, pointers are the text the guard writes. A file a person changed no longer matches, so it stays.
The Vault (notes, secrets, profile) is never touched.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from nexgen_core import file_modes, files, folder_users, guard_instructions, openclaw_instructions, paths, retired_nightly_schedule
from nexgen_core import retired_update_check, scheduler, scheduler_startup, shims, worker_trace
from nexgen_core.i18n import t
from nexgen_core.jsonc import parse_jsonc, set_jsonc_top_level_value
from nexgen_core.mcp_render import load_json_object
from nexgen_core.processes import no_window_kwargs
from nexgen_core.scheduler_templates import WINDOWS_TASKS
from nexgen_core.skill_backups import is_link

#: Everything the engine names inside the state folder, which is shared with other programs. A test reads every
#: `state_dir / name` in the engine against this list, so a new one cannot be forgotten.
STATE_NAMES = (
    "agent-guard-liveness", "agent-healthcheck.state", "agent-sync.lock", "deploy-backups", "deps", "dreaming", "groom.lock",
    "guardrail", "installed-skill-versions.json", "lazy-mcp-audit.jsonl", "mcp-manifest.lock", "mcp-state.json",
    "mcp-trials.json", "nexgen", "nexgen-gate-memory", "nexgen-test-slots", "nexgen-update.holder.json",
    "nexgen-update.journal.json", "nexgen-update.lock", "nightly.json", "orca-quota.json", "plugins/claude", "scheduled-task-logon-attempt",
    "skill-target.lock", "skills-tool", "spaces-registry.lock", "start-agent-heartbeat-hidden.vbs", "sudoers",
    "start-agent-sync-hidden.vbs", "start-agent-nightly-hidden.vbs", "nexgen-update-check-hidden.vbs", "third-party-bump.lock", "unsaved-sessions",
    "update-aligned-version", "update-channel", "update-log", "update-rescue", "update-rescue.part", "update-side",
    "update-unattended-ceiling", "vault-groom",
    "worker-trace.log",
)
#: In the state folder but not removed: the person's logins, and their files an update set aside.
STATE_KEPT = ("browser-profile", "update-kept")
_UNITS = ("agent-sync.service", "agent-sync.timer", "agent-heartbeat.service", "agent-heartbeat.timer",
          "agent-alert@.service", retired_nightly_schedule.SERVICE, retired_nightly_schedule.TIMER)
#: Tasks of older versions: a sync already deletes them wherever it finds them.
_RETIRED_TASKS = (retired_nightly_schedule.TASK, scheduler.LEGACY_UPDATE_CHECK_TASK, scheduler.LEGACY_CHROME_TASK)


class Removal:
    """One pass over the machine. With `apply` off it only records what it would do."""

    def __init__(self, home: Path, apply: bool) -> None:
        self.home, self.apply = home, apply
        self.vault = paths.resolve_vault_data(home)
        self.engine = paths.resolve_engine_root(home)
        self.hooks = self.engine / "agent-universal-layer" / "hooks"
        self.done: list[str] = []
        self.pending: dict[Path, str] = {}  # configurations as they will read without the engine's entries
        self.kept: list[str] = []
        self.refused = False  # a task Windows would not delete: its scripts must stay
        vault_hooks = self.vault / "03-INFRA" / "agent-universal-layer" / "permissions" / "hooks"
        self.ours = {p.read_bytes() for folder in (self.hooks, vault_hooks) if folder.is_dir()
                     for p in folder.rglob("*") if p.is_file()}

    def drop(self, path: Path) -> None:
        """Removes a file, a link or a whole folder, then the folders it leaves empty."""
        if not (path.exists() or is_link(path)):
            return
        self.done.append(str(path))
        if not self.apply:
            return
        if path.is_dir() and not is_link(path):
            if not worker_trace.remove(path):  # git writes its objects read-only, which Windows will not delete as they are
                self.kept.append(t("{path}: could not be removed whole, delete it by hand", path=path))
        else:
            path.unlink()
        for parent in path.parents:
            if parent == self.home or is_link(parent) or not paths.is_inside(parent, self.home) or any(parent.iterdir()):
                break
            parent.rmdir()

    def write(self, path: Path, data: bytes) -> None:
        if self.apply:
            if path.is_symlink():  # never write through a link: an instruction file may point into the Vault
                path.unlink()
            files.atomic_write_bytes(path, data)

    def read(self, path: Path) -> str:
        return self.pending[path] if path in self.pending else path.read_bytes().decode("utf-8")

    def rewrite(self, path: Path, text: str, what: str) -> None:
        self.done.append(f"{path}: {what}")
        self.pending[path] = text

    def schedule(self) -> None:
        """Everything that starts the engine by itself, in this version or an older one."""
        from nexgen_local import gate_startup  # asks for the engine's libraries, which a cut removal no longer has

        units = self.home / ".config" / "systemd" / "user"
        notice = [p for p in retired_update_check._candidates(self.home)
                  if p.is_file() and retired_update_check._carries_signs(p)]
        present = [units / name for name in _UNITS if (units / name).is_file()] + [p for p in notice if p.parent == units]
        read = not scheduler.host_mutations_disabled()
        systemctl = scheduler._resolve_cmd("systemctl") if read and self.apply and present else None
        if systemctl:
            timers = [p.name for p in present if p.suffix == ".timer"]
            scheduler._run_external([systemctl, "--user", "disable", "--now", *timers])
        appdata = Path(os.environ.get("APPDATA") or self.home / "AppData" / "Roaming")
        startup = scheduler_startup.startup_script(appdata)
        sign_in = [startup] if scheduler_startup.is_engine_startup_script(startup) else []
        sign_in += startup.parent.glob(startup.name + "*.bak")  # Windows opens every file in that folder
        sign_in += filter(gate_startup._ours, [startup.with_name(gate_startup.STARTUP_NAME)])
        links = [link for name in [*_UNITS, *(p.name for p in notice)] for link in units.glob(f"*.wants/{name}")]
        for path in dict.fromkeys([*present, *links, *notice, *sign_in]):
            self.drop(path)
        if systemctl:
            scheduler._run_external([systemctl, "--user", "daemon-reload"])
        if read and sys.platform == "win32":
            self.scheduled_tasks()

    def scheduled_tasks(self) -> None:
        """Today's Windows tasks only when they start a script of this home; the retired ones wherever they are."""
        state = str(self.home / ".local" / "state")
        for task in (*WINDOWS_TASKS, *_RETIRED_TASKS):
            query = scheduler._run_external(["schtasks.exe", "/Query", "/TN", task, "/XML"])
            if query.returncode or task in WINDOWS_TASKS and state not in html.unescape(query.stdout):
                continue
            if not self.apply or scheduler._delete_scheduled_task(task):
                self.done.append(t("scheduled task '{name}'", name=task))
            else:
                self.refused = True
                self.kept.append(t("scheduled task '{name}': Windows refused; from an administrator terminal run "
                                   "schtasks /Delete /TN \"{name}\" /F, then uninstall again", name=task))

    def hook_entries(self) -> None:
        """The handlers in each CLI's hook list that run one of the engine's scripts; every other hook stays."""
        from nexgen_core.save_reminders import drop_handlers

        needles = tuple(p.name for p in self.hooks.glob("*.mjs"))
        for path in (paths.claude_settings(self.home), paths.codex_home(self.home) / "hooks.json",
                     paths.antigravity_hooks(self.home)):
            if not path.is_file():
                continue
            try:
                data = load_json_object(path)
            except ValueError as exc:  # nexgen: allow reason="a broken list is the person's to mend; it is named and left"
                self.kept.append(t("{path}: cannot be read, left as it is ({error})", path=path, error=exc))
                continue
            before = json.dumps(data, sort_keys=True)
            for key in [k for k in data if k.startswith("nexgen-")]:
                del data[key]
            events = data.get("hooks")
            if isinstance(events, dict):
                for event, groups in list(events.items()):
                    if isinstance(groups, list) and drop_handlers(groups, needles) and not groups:
                        del events[event]
                if not events and json.dumps(data, sort_keys=True) != before:
                    del data["hooks"]
            if json.dumps(data, sort_keys=True) != before:
                self.rewrite(path, json.dumps(data, indent=2) + "\n", t("engine hooks removed"))
        self.shell_rule()

    def shell_rule(self) -> None:
        """OpenCode's `shell: ask` rule, when the sidecar says the engine put it there to answer it itself."""
        path = paths.opencode_config_path(self.home)
        sidecar = path.parent / "plugins" / "nexgen-guardrail" / "nexgen-guardrail.config.json"
        if not (path.is_file() and sidecar.is_file() and json.loads(sidecar.read_text(encoding="utf-8")).get("autoAllow")):
            return
        raw = self.read(path)
        rules = parse_jsonc(raw).get("permissions") or []
        kept = [r for r in rules if r != {"action": "shell", "resource": "*", "effect": "ask"}]
        if kept != rules:
            self.rewrite(path, set_jsonc_top_level_value(raw, "permissions", kept), t("engine permission rule removed"))

    def hook_files(self) -> None:
        """The scripts and settings copied beside each CLI. A script that differs from the engine's was changed."""
        opencode = paths.opencode_config_path(self.home).parent
        folders = [paths.claude_settings(self.home).parent, paths.codex_home(self.home),
                   paths.antigravity_hooks(self.home).parent, opencode, *opencode.glob("plugins/nexgen-*")]
        names = {p.name for p in self.hooks.iterdir()}
        for folder in folders:
            plugin = folder.name.startswith("nexgen-")
            found = [folder / n for n in (*names, "index.mjs" if plugin else "")] + list(folder.glob("nexgen-guardrail-hooks/*"))
            for path in filter(Path.is_file, found):
                if path.read_bytes() in self.ours:
                    self.drop(path)
                elif plugin or path.name.startswith("nexgen-"):
                    self.kept.append(t("{path}: changed by you", path=path))
            for sidecar in folder.glob("nexgen-*.config.json"):
                self.drop(sidecar)
        from nexgen_core.runtimes import REGISTRY
        from nexgen_core.save_reminders import ReminderSettings

        if self.apply and REGISTRY["dsh"].is_installed(self.home):  # its profiles: the adapter owns their layout
            REGISTRY["dsh"].install_save_reminders(self.home, self.hooks, ReminderSettings(enabled=False, cleanup=False))

    def connectors(self) -> None:
        """MCP entries the renderer remembers declaring, taken back by rendering an empty manifest."""
        from nexgen_core.renderer import McpRenderer

        renderer = McpRenderer(vault_data=self.vault, engine_root=self.engine, home=self.home)
        main = paths.antigravity_config(self.home)  # the renderer also links or copies it to three other places
        for copy in self.home.glob(".gemini/antigravity*/mcp_config.json"):
            if copy.is_symlink():  # where the system makes links, the renderer's copy is one
                if copy.resolve() == main.resolve():
                    self.drop(copy)
            elif main.is_file() and copy.read_bytes() == main.read_bytes():
                self.rewrite(copy, "{}", t("engine copy removed"))
        with tempfile.TemporaryDirectory() as scratch:
            renderer.manifest_path = Path(scratch) / "manifest.yaml"
            files.atomic_write_text(renderer.manifest_path, "schema_version: 1\nservers: {}\n")
            for target in ("claude", "claude-desktop", "antigravity", "opencode", "codex", "openclaw", "dsh"):
                try:
                    changes = renderer.pending_changes(target)
                except Exception as exc:  # noqa: BLE001 - one unreadable config must not keep the rest installed
                    self.kept.append(t("{cli} connectors, not removed: {error}", cli=target, error=exc))
                    continue
                for path, text in changes.items():
                    # Only a change of content: a file already clean is not laid out again.
                    if path.is_file() and not _empty(now := _data(self.read(path), path)) and now != _data(text, path):
                        self.rewrite(path, text, t("engine connectors removed"))

    def pointers(self) -> None:
        """The instruction files the guard points at the Vault, when they still say only what it wrote."""
        canon = paths.canonical_instructions(self.vault)
        claude = guard_instructions.claude_pointer_path(self.home)
        engine = self.engine_texts()
        if claude.is_file() and _plain(self.read(claude)) not in engine and f"@{canon}" in self.read(claude):
            self.rewrite(claude, self.read(claude).replace(f"\n@{canon}\n", ""), t("the NeXgen rules line removed"))
        for path in (claude, *self.instruction_files()):
            if path.is_file() and _plain(self.read(path)) in engine:
                self.rewrite(path, "", t("engine instructions removed"))
        for workspace in openclaw_instructions.workspaces(self.home / ".openclaw" / "openclaw.json", self.home):
            target = workspace / "AGENTS.md"
            block = openclaw_instructions.instruction_block(canon)
            if target.is_file():
                text = self.read(target)
                sep = "\r\n" if "\r\n" in text else "\n"
                if block.replace("\n", sep) in text:
                    self.rewrite(target, text.replace(block.replace("\n", sep) + sep, ""), t("engine block removed"))

    def instruction_files(self) -> tuple[Path, ...]:
        return (paths.codex_home(self.home) / "AGENTS.md", self.home / ".gemini" / "config" / "AGENTS.md",
                paths.opencode_config_path(self.home).parent / "AGENTS.md", self.home / ".dsh" / "AGENTS.md")

    def engine_texts(self) -> set[str]:
        """What an instruction file says when the engine wrote all of it."""
        canon = paths.canonical_instructions(self.vault)
        core = [canon.read_bytes().decode("utf-8")] if canon.is_file() else []
        return {_plain(text) for text in (guard_instructions._claude_pointer_text(canon), *core)}

    def settle(self) -> None:
        """Writes each configuration once, and decides which of the engine's safety copies can go.

        A file that reads as the person's copy did is put back byte for byte. A file is removed only when nothing
        is left in it and no copy says the person had it. A copy goes only when all it holds is still in the file.
        """
        engine = self.engine_texts()
        configs = [paths.claude_settings(self.home), self.home / ".claude.json", paths.codex_home(self.home) / "config.toml",
                   paths.codex_home(self.home) / "hooks.json", paths.antigravity_hooks(self.home),
                   paths.opencode_config_path(self.home), paths.claude_desktop_config(self.home),
                   paths.openclaw_config(self.home), guard_instructions.claude_pointer_path(self.home),
                   *self.home.glob(".gemini/*/mcp_config.json"), *self.instruction_files()]
        for path in dict.fromkeys([*configs, *self.pending]):
            copies = sorted((c for c in path.parent.glob(f"{path.name}.*")
                             if files._ENGINE_BACKUP.match(c.name[len(path.name):])), key=lambda c: c.stat().st_mtime_ns)
            if not path.is_file():
                self.kept += [t("{path}: safety copy of a file that is gone", path=c) for c in copies]
                continue
            was = _data(path.read_bytes().decode("utf-8"), path, engine)
            after = self.pending.get(path)
            now = was if after is None else _data(after, path, engine)
            source = next((c for c in copies if _person(c, path, engine) == now and now is not None), None) \
                if after is not None else None
            if path.suffix == ".md" and after == "":
                source = next((c for c in copies if _person(c, path, engine)), None)
            gone = after is not None and source is None and _empty(now) and len(copies) < 3
            left = (lambda c: False) if now is None else lambda c: _within(_person(c, path, engine), now) \
                and _comments(c) <= _comments(path)
            for copy in copies:
                if copy != source:
                    if left(copy):
                        self.drop(copy)
                    else:
                        self.kept.append(t("{path}: safety copy that may hold something of yours", path=copy))
            if gone:
                self.drop(path)
            elif source is not None:
                self.write(path, source.read_bytes())
                self.drop(source)
            elif after is not None:
                self.write(path, after.encode("utf-8"))
        if self.apply:
            file_modes.give_back(list(dict.fromkeys(configs)), self.home)

    def skills(self) -> None:
        """Views that are links into the library or copies of it, then the library the engine materialized."""
        from nexgen_core.skill_sources import same_tree_content
        from nexgen_core.skills import SkillMaterializer

        mat = SkillMaterializer(vault_data=self.vault, engine_root=self.engine, home=self.home)
        library = sorted(mat.library_dir.iterdir()) if mat.library_dir.is_dir() else []
        for folder in mat.discovery_dirs:
            for view in sorted(folder.iterdir()) if folder.is_dir() else []:
                source = mat.library_dir / view.name
                if is_link(view) and paths.is_inside(view.resolve(), mat.library_dir.resolve()) \
                        or source.is_dir() and same_tree_content(source, view):
                    self.drop(view)
        declared = mat.load_manifest()
        for entry in library:
            source = declared[entry.name].source_path if entry.name in declared else None
            if entry.is_symlink() or entry.name in declared and (source is None or is_link(entry) or same_tree_content(source, entry)):
                self.drop(entry)
            else:
                self.kept.append(t("{path}: changed by you", path=entry))
        self.drop(mat.active_dir / "INDEX.md")
        self.drop(self.home / ".agents" / "cache" / "github-skills")

    def environment(self) -> None:
        """The engine's Python environment: renamed first, so a cut removal never leaves half of one in place."""
        folder, aside = _environment_folders(self.home)
        self.drop(aside)  # what an earlier cut left
        if not folder.exists():
            return
        self.drop(folder / "runtime" / ".provisioned")  # whatever is cut from here on is rebuilt, never trusted
        running = paths.is_inside(Path(sys.prefix), folder) and sys.platform == "win32"
        if running and self.apply:
            # Windows holds the files of the Python that runs this: the base one removes them once we are gone.
            self.done.append(str(folder))
            code = "import shutil,sys,time\nfor _ in range(60):\n time.sleep(1); shutil.rmtree(sys.argv[1], True)"
            subprocess.Popen([sys._base_executable, "-I", "-c", code, str(folder)], **no_window_kwargs())
            return
        if self.apply:
            try:
                os.replace(folder, aside)
            except OSError:  # nexgen: allow reason="in use (Windows): it is removed where it is, which drop reports"
                aside = folder
        else:
            aside = folder
        self.drop(aside)

    def engine_itself(self) -> None:
        """State, the engine's Python environment, its installed copy and the commands, which go last."""
        state = paths.resolve_state_dir(self.home)
        for name in STATE_NAMES:
            if not (self.refused and name.endswith(".vbs")):
                self.drop(state / name)
        self.kept += [t("{path}: holds something of yours (logins, or files an update set aside)", path=state / name) for name in STATE_KEPT if (state / name).is_dir()]
        self.drop(paths.claude_desktop_config(self.home).with_suffix(".managed.json"))  # names the renderer declared
        conf = self.home / ".config" / "environment.d"
        for path in conf.glob("*.conf") if conf.is_dir() else []:
            if path.read_text(encoding="utf-8", errors="replace").startswith("# Written by 'nexgen init'."):
                self.drop(path)
        self.environment()
        clone = self.home / paths.ENGINE_DIRNAME
        if (clone / ".git").is_dir() and not paths.is_inside(self.vault, clone):
            changed = [line for line in _git(clone, "status", "--porcelain", "--ignored") if "__pycache__" not in line]
            if changed:
                self.kept.append(t("{path}: changed by you", path=clone))
            elif (_git(clone, "rev-list", "-1", "HEAD", "--branches", "--not", "--remotes", "--tags")
                    or _git(clone, "stash", "list")):
                self.kept.append(t("{path}: holds commits or a stash that exist only here", path=clone))
            else:
                self.drop(clone)
        suffix = ".cmd" if sys.platform == "win32" else ""
        for launcher in sorted((self.home / ".local" / "bin").glob(f"*{suffix}")):
            if launcher.is_file() and shims._is_engine_launcher(launcher):
                self.drop(launcher)
        if unsaved := _git(self.vault, "status", "--porcelain"):
            self.kept.append(t("{path}: {count} file(s) not committed, left as they are", path=self.vault, count=len(unsaved)))


def _environment_folders(home: Path) -> tuple[Path, Path]:
    """Where the engine's environment is, and the name it takes while it is being removed."""
    folder = paths.resolve_runtime_dir(home).parent
    return folder, folder.with_name(folder.name + ".removing")


def sweep_leftover(home: Path | None = None) -> Path | None:
    """Removes the environment a cut removal left aside, once another one is installed; returns what went.

    Only the engine's own: its name, holding nothing but the environment, and no running process using it.
    """
    folder, aside = _environment_folders(paths.resolve_home(home))
    if aside.name != f"{paths.RUNTIME_SUBPATH[-2]}.removing" or not folder.is_dir():
        return None
    if is_link(aside) or not aside.is_dir() or any(entry.name != paths.RUNTIME_SUBPATH[-1] for entry in aside.iterdir()):
        return None
    try:
        used = folder_users.using(aside, folder_users.running())
    except folder_users.Unreadable:  # nexgen: allow reason="when nobody can be asked the folder stays"
        return None
    return aside if not used and worker_trace.remove(aside) else None


def cut_short(home: Path | None = None) -> bool:
    """Whether a removal was cut while taking the environment away: everything before it was already done."""
    folder, aside = _environment_folders(paths.resolve_home(home))
    return aside.is_dir() and not folder.exists()


def finish(argv: list[str]) -> int:
    """`nexgen uninstall` on a computer whose environment is already gone: no third-party library is needed."""
    parser = argparse.ArgumentParser(prog="nexgen")
    register(parser.add_subparsers())
    args = parser.parse_args(["uninstall", *argv])
    return args.func(args)


def _git(folder: Path, *args: str) -> list[str]:
    """The lines git answers for this folder; a status that cannot be read counts as one change."""
    if not (folder / ".git").exists():
        return []
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60, check=False, **no_window_kwargs())
    return done.stdout.splitlines() if done.returncode == 0 else [done.stderr]


def _plain(text: str) -> str:
    return text.replace("\r\n", "\n")


def _data(text: str, path: Path, engine: set[str] = frozenset()) -> object:
    """What a configuration says, without the empty containers; None when it cannot be read.

    An instruction file says its text, and nothing when the engine wrote all of it.
    """
    if path.suffix == ".md":
        return "" if _plain(text) in engine else text
    try:
        text = text.removeprefix("\ufeff")
        data = tomllib.loads(text) if path.suffix == ".toml" else parse_jsonc(text or "{}")
    except ValueError:  # nexgen: allow reason="a configuration that cannot be read is not proved anything: it and its copies stay"
        return None
    return _pruned(data)


def _pruned(value: object) -> object:
    if not isinstance(value, dict):
        return value
    kept = {key: _pruned(item) for key, item in value.items()}
    return {key: item for key, item in kept.items() if item not in ({}, [])}


def _person(copy: Path, path: Path, engine: set[str]) -> object:
    return _data(copy.read_bytes().decode("utf-8", errors="replace"), path, engine)


def _empty(data: object) -> bool:
    return data == "" or isinstance(data, dict) and set(data) <= {"$schema"}


def _within(old: object, new: object) -> bool:
    """Whether everything `old` says is still said by `new`."""
    if isinstance(old, dict):
        return isinstance(new, dict) and all(key in new and _within(item, new[key]) for key, item in old.items())
    if isinstance(old, list):
        return isinstance(new, list) and all(any(_within(item, other) for other in new) for item in old)
    return old == "" or old == new


def _comments(path: Path) -> set[str]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return set() if path.name.endswith(".md") else {line.strip() for line in lines if line.strip().startswith(("//", "#"))}


def run(home: Path | None = None, apply: bool = False) -> Removal:
    """The whole removal, in the order that keeps each step's evidence in place for the next."""
    removal = Removal(paths.resolve_home(home), apply)
    steps = (removal.schedule, removal.connectors, removal.hook_entries, removal.pointers, removal.settle,
             removal.hook_files, removal.skills, removal.engine_itself)
    for step in steps[-1:] if cut_short(removal.home) else steps:
        step()
    return removal


def cmd_uninstall(args: argparse.Namespace) -> int:
    apply = args.yes and not args.dry_run
    result = run(apply=apply)
    if args.json:
        print(json.dumps({"ok": True, "applied": apply, "removed": result.done, "kept": result.kept,
                          "vault": str(result.vault)}, indent=2, ensure_ascii=False))
        return 0
    print(t("Removed:") if apply else t("This would be removed (run 'nexgen uninstall --yes' to do it):"))
    for line in result.done or [t("nothing: the engine has nothing left here")]:
        print(f"  {line}")
    for line in result.kept:
        print(t("Kept: {what}", what=line))
    print(t("Your notes, secrets and profile stay in {vault}. Delete that folder yourself only if you no longer "
            "want them.", vault=result.vault))
    return 0


def register(sub) -> None:
    p = sub.add_parser("uninstall", help=t("Remove NeXgen from this computer; your notes stay"))
    p.add_argument("--yes", action="store_true", help=t("Do it; without this it only shows what would go"))
    p.add_argument("--dry-run", dest="dry_run", action="store_true", help=t("Only show what would go"))
    p.add_argument("--json", action="store_true", help=t("Output in JSON format"))
    p.set_defaults(func=cmd_uninstall)
