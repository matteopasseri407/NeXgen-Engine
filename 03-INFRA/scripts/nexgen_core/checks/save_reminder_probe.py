"""Whether the deployed save reminder scripts really answer, not only whether they are registered.

One job: run each script a CLI would run, hidden and with a short limit, on an event that changes
nothing, and name those that do not answer. A registration pointing at a missing or broken file looks
healthy from the CLI's own settings, and the CLI treats its failure as a passing error.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
# Bound here: looking for node is not looking for a CLI, which is what stand-ins for `shutil.which` fake.
from shutil import which

from nexgen_core.processes import no_window_kwargs
from nexgen_core.save_reminders import CHECKPOINT_NAME, SCRIPT_NAME

TIMEOUT_SECONDS = 10
#: OpenCode's plugin is loaded and set up against a stand-in that only records the hook's name.
_LOAD_PLUGIN = (
    "const m = await import(process.argv[1]); let name;"
    " await m.default.setup({ session: { hook: async (n) => { name = n; } } });"
    " console.log(JSON.stringify({ ok: name === 'compaction' }));"
)
_SESSION_START = '{"hook_event_name": "SessionStart", "source": "resume"}'


def _answer(argv: list[str], stdin: str, cwd: Path) -> dict | None:
    """The JSON object the script printed, or None when it did not run, answer or finish in time."""
    try:
        done = subprocess.run(
            argv, input=stdin, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=TIMEOUT_SECONDS, check=False, **no_window_kwargs(),
        )
        answer = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):  # nexgen: allow reason="any of these is the failure this probe reports by name"
        return None
    return answer if isinstance(answer, dict) else None


def _script_probes(cli: str, directory: Path, node: str) -> list[tuple[str, list[str], str]]:
    """`(file name, command, stdin)` for each script this CLI runs."""
    if cli == "opencode":
        plugin = directory / "index.mjs"
        return [(plugin.name, [node, "--input-type=module", "-e", _LOAD_PLUGIN, plugin.as_uri()], "")]
    probes = [(SCRIPT_NAME, [node, str(directory / SCRIPT_NAME), cli, "selftest"], "{}")]
    if cli != "codex":  # Codex has no start hook; the harness runs the checkpoint as Claude does
        checkpoint = [node, str(directory / CHECKPOINT_NAME), "antigravity" if cli == "antigravity" else "claude"]
        probes.append((CHECKPOINT_NAME, checkpoint, _SESSION_START))
    return probes


def broken_scripts(cli: str, directory: Path | None) -> list[str]:
    """The files of this CLI's reminders that are missing or do not answer; none when node is not here."""
    node = which("node")
    if directory is None or not node:
        return []
    broken = []
    for name, argv, stdin in _script_probes(cli, directory, node):
        answer = _answer(argv, stdin, directory) if (directory / name).is_file() else None
        if answer is None or answer.get("ok") is False:
            broken.append(name)
    return broken
