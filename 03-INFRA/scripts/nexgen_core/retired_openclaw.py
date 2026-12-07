"""Takes back what 3.x put into OpenClaw.

One job: OpenClaw is still served (servers, skills, instructions), but its guard plugin and its hourly job are
gone from the engine, and the copies on a machine now call removed commands. The job goes through OpenClaw's
own command, the plugin's two entries leave `openclaw.json`, and the folder goes only when its manifest says it
is the engine's. Whatever cannot be done is left in place for the doctor to name.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nexgen_core.files import atomic_write_text, backup_file
from nexgen_core.i18n import t
from nexgen_core.mcp_render import load_json_object
from nexgen_core.paths import openclaw_config
from nexgen_core.processes import no_window_kwargs, windows_command_argv
from nexgen_core.scheduler import host_mutations_disabled

PLUGIN_ID = "nexgen"
#: How 3.4.0 declared the hourly job, and the name it gave it.
JOB_KEY = "nexgen:context-guard"
JOB_NAME = "nexgen-context-guard"
#: Where the answer about the job is kept, so a clean machine is not asked again every half hour.
RECORD_PARTS = ("nexgen", "openclaw-retired.json")

Run = Callable[[list[str]], "subprocess.CompletedProcess[str]"]
Which = Callable[[str], "str | None"]


def present(home: Path, which: Which = shutil.which) -> bool:
    """Whether OpenClaw is on this machine at all."""
    return openclaw_config(home).is_file() or bool(which("openclaw"))


def plugin_dir(home: Path) -> Path:
    """Where 3.x deposited the plugin."""
    return openclaw_config(home).parent / "extensions" / PLUGIN_ID


def plugin_state(home: Path) -> str:
    """`absent`, `ours` (its manifest says so) or `foreign` (anything that cannot prove it)."""
    folder = plugin_dir(home)
    if not folder.is_symlink() and not folder.exists():
        return "absent"
    if folder.is_symlink() or not folder.is_dir():
        return "foreign"
    try:
        manifest = json.loads((folder / "openclaw.plugin.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="an unreadable manifest cannot prove the folder is ours: it stays and the doctor names it"
        return "foreign"
    ours = (isinstance(manifest, dict) and manifest.get("id") == PLUGIN_ID
            and "NeXgen" in f"{manifest.get('name')} {manifest.get('description')}")
    return "ours" if ours else "foreign"


def without_plugin(config: dict[str, Any]) -> dict[str, Any] | None:
    """`config` without the plugin in `plugins.allow` and `plugins.entries`, or None when it names neither."""
    plugins = config.get("plugins")
    if not isinstance(plugins, dict):
        return None
    cleaned = dict(plugins)
    allow, entries = plugins.get("allow"), plugins.get("entries")
    if isinstance(allow, list) and PLUGIN_ID in allow:
        cleaned["allow"] = [name for name in allow if name != PLUGIN_ID]
    if isinstance(entries, dict) and PLUGIN_ID in entries:
        cleaned["entries"] = {name: value for name, value in entries.items() if name != PLUGIN_ID}
    return None if cleaned == plugins else {**config, "plugins": cleaned}


def job_record(state_dir: Path) -> dict[str, str]:
    """What the last attempt on the hourly job found; empty when there was none."""
    try:
        data = json.loads(state_dir.joinpath(*RECORD_PARTS).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="no record means the job has not been checked yet, and the next sync checks it"
        return {}
    return data if isinstance(data, dict) else {}


def retire(home: Path, state_dir: Path, log: Callable[[str], None], *,
           run: Run | None = None, which: Which = shutil.which) -> None:
    """The whole step; on a machine without OpenClaw, or already clean, it does nothing."""
    if not present(home, which):
        return
    _retire_job(state_dir, log, run, which)
    _retire_plugin(home, log)


def _retire_job(state_dir: Path, log: Callable[[str], None], run: Run | None, which: Which) -> None:
    """Removes the hourly context guard through `openclaw cron`, and records the answer."""
    if job_record(state_dir).get("job") == "gone":
        return
    if run is None:
        if host_mutations_disabled():
            return
        run = run_command
    exe = which("openclaw")
    if not exe:
        _record(state_dir, "pending", "the openclaw command is not on PATH")
        return
    listed = run([exe, "cron", "list", "--all", "--json"])
    jobs = _jobs(listed.stdout) if listed.returncode == 0 else None
    if jobs is None:
        _record(state_dir, "pending", "openclaw did not list its jobs")
        return
    for job in jobs:
        if job.get("declarationKey") != JOB_KEY and job.get("name") != JOB_NAME:
            continue
        job_id = str(job.get("id") or job.get("jobId") or "")
        if not job_id or run([exe, "cron", "rm", job_id]).returncode != 0:
            _record(state_dir, "pending", "openclaw refused to remove the job")
            return
        log(t("OpenClaw: removed the hourly job {name}, which ran a command the engine no longer has", name=JOB_NAME))
    _record(state_dir, "gone", "")


def _retire_plugin(home: Path, log: Callable[[str], None]) -> None:
    """The entries first, then the folder: a configuration must never name a plugin that is no longer there."""
    state = plugin_state(home)
    if state == "foreign":
        return
    config_path = openclaw_config(home)
    if config_path.is_file():
        try:
            config = load_json_object(config_path)
        except ValueError:  # nexgen: allow reason="a file that cannot be read may still name the plugin: both stay and the doctor says so"
            return
        cleaned = without_plugin(config)
        if cleaned is not None:
            backup_file(config_path, tag="retire")
            # `resolve` so a configuration linked from a dotfiles folder stays a link.
            atomic_write_text(config_path.resolve(), json.dumps(cleaned, indent=2, ensure_ascii=False) + "\n")
            log(t("OpenClaw: removed the engine's old plugin from {path}; restart the OpenClaw gateway if it is running",
                  path=config_path))
    if state == "ours":
        shutil.rmtree(plugin_dir(home))
        log(t("OpenClaw: removed the engine's old plugin folder {path}", path=plugin_dir(home)))


def _jobs(stdout: str) -> list[dict[str, Any]] | None:
    """The rows `cron list --json` printed, or None when it printed something else."""
    try:
        payload = json.loads(stdout or "")
    except ValueError:  # nexgen: allow reason="text that is not JSON is a scheduler that did not answer, never an empty job list"
        return None
    rows = payload.get("jobs") if isinstance(payload, dict) else payload
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else None


def _record(state_dir: Path, job: str, reason: str) -> None:
    path = state_dir.joinpath(*RECORD_PARTS)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps({"job": job, "reason": reason}, indent=2) + "\n")


def run_command(argv: list[str]) -> "subprocess.CompletedProcess[str]":
    """One call to another program's command line: no window, bounded, and a failure is an exit code."""
    try:
        return subprocess.run(
            windows_command_argv(argv), stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", check=False, timeout=60, **no_window_kwargs(),
        )
    except (OSError, subprocess.SubprocessError) as exc:  # nexgen: allow reason="a command that cannot start or hangs is a failed command, which the caller records"
        return subprocess.CompletedProcess(argv, 1, "", f"{type(exc).__name__}: {exc}")
