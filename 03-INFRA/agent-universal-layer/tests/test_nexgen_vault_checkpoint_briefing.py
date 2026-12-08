"""The Claude vault-checkpoint hook finds its briefing even when deployed alone.

The old vault agent-sync copied only the `.mjs` into `~/.claude/`; since the
briefing text moved into `vault-briefing.txt`, a lone script must still read the
text the installed engine carries instead of going silent.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
SCRIPT = HOOKS / "claude-vault-checkpoint.mjs"
TEXT = (HOOKS / "vault-briefing.txt").read_text(encoding="utf-8").strip()

#: Resolved before any test narrows `PATH`: on POSIX the child's own `PATH` is the one
#: searched, so a test that empties it to hide the engine would also hide `node`.
NODE = shutil.which("node") or "node"


def _run(script: Path, env: dict[str, str], source: str = "resume") -> str:
    event = json.dumps({"hook_event_name": "SessionStart", "source": source})
    done = subprocess.run(
        [NODE, str(script)], input=event, capture_output=True, text=True,
        encoding="utf-8", env=env, timeout=60, check=False,
    )
    assert done.returncode == 0
    return done.stdout


def _env(home_dir: Path, **extra: str) -> dict[str, str]:
    """The environment one hook run sees: a home of its own."""
    env = {k: v for k, v in os.environ.items() if k not in ("AGENT_ENGINE_ROOT",)}
    env.update(HOME=str(home_dir / "home"), USERPROFILE=str(home_dir / "home"), **extra)
    return env


def test_a_lone_script_reads_the_text_the_engine_carries(tmp_path: Path) -> None:
    lone = tmp_path / "claude" / SCRIPT.name
    lone.parent.mkdir(parents=True)
    shutil.copyfile(SCRIPT, lone)
    engine = tmp_path / "engine" / "03-INFRA"
    (engine / "agent-universal-layer" / "hooks").mkdir(parents=True)
    shutil.copyfile(HOOKS / "vault-briefing.txt", engine / "agent-universal-layer" / "hooks" / "vault-briefing.txt")

    out = _run(lone, _env(tmp_path, AGENT_ENGINE_ROOT=str(engine)))
    assert json.loads(out)["hookSpecificOutput"]["additionalContext"] == TEXT


def test_the_text_beside_the_script_wins(tmp_path: Path) -> None:
    here = tmp_path / "claude"
    here.mkdir()
    shutil.copyfile(SCRIPT, here / SCRIPT.name)
    (here / "vault-briefing.txt").write_text("beside", encoding="utf-8")

    out = _run(here / SCRIPT.name, _env(tmp_path))
    assert json.loads(out)["hookSpecificOutput"]["additionalContext"] == "beside"


def test_no_text_anywhere_is_silence_not_an_error(tmp_path: Path) -> None:
    lone = tmp_path / "claude" / SCRIPT.name
    lone.parent.mkdir(parents=True)
    shutil.copyfile(SCRIPT, lone)

    assert _run(lone, _env(tmp_path)) == ""


def test_the_briefing_is_true_for_a_new_session_too() -> None:
    """Antigravity hands it to a brand new session: it must not claim one was resumed or summarized."""
    assert TEXT.startswith("[KnowledgeVault briefing] If the task touches")
    assert "resumed" not in TEXT and "compacted" not in TEXT


def test_a_fresh_session_receives_nothing(tmp_path: Path) -> None:
    """A start with nothing lost has nothing to re-ground: the hook stays silent."""
    here = tmp_path / "claude"
    here.mkdir()
    shutil.copyfile(SCRIPT, here / SCRIPT.name)
    (here / "vault-briefing.txt").write_text("beside", encoding="utf-8")

    assert _run(here / SCRIPT.name, _env(tmp_path), source="startup") == ""
