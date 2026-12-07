"""A bot starts the engine with stdin closed: nothing may wait for a key that never comes."""
from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
HELPER = SCRIPTS / "nexgen_core" / "keyboard.py"


def test_secret_set_with_stdin_on_the_null_device_exits_3_at_once(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NEXGEN_", "AGENT_", "XDG_"))}
    env.update(
        HOME=str(tmp_path), USERPROFILE=str(tmp_path), APPDATA=str(tmp_path / "roaming"),
        LOCALAPPDATA=str(tmp_path / "local"), AGENT_VAULT_DATA=str(tmp_path / "vault"),
        NEXGEN_DISABLE_HOST_MUTATIONS="1", NEXGEN_LANG="en", PYTHONPATH=str(SCRIPTS), PYTHONUTF8="1",
    )
    # No window: before the fix the hidden prompt read the console, and here it must not be the developer's.
    done = subprocess.run(
        [sys.executable, "-c", "import sys; from nexgen_core.cli import main; sys.exit(main())",
         "secret", "set", "SOME_NAME"],
        env=env, cwd=tmp_path, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
        timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    assert done.returncode == 3, done.stdout + done.stderr
    assert "no keyboard here, nothing was stored" in done.stdout
    assert "nexgen secret set SOME_NAME" in done.stdout


def _bare_questions(tree: ast.AST) -> list[int]:
    """Lines that ask without the shared helper: `input`, `getpass`, called or handed over as a default."""
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "input" and isinstance(node.ctx, ast.Load):
            lines.append(node.lineno)
        elif isinstance(node, ast.Attribute) and node.attr == "getpass":
            lines.append(node.lineno)
        elif isinstance(node, ast.ImportFrom) and node.module == "getpass" and any(a.name == "getpass" for a in node.names):
            lines.append(node.lineno)
    return lines


def test_every_question_of_the_engine_goes_through_the_keyboard_helper() -> None:
    found = [
        f"{path.relative_to(SCRIPTS).as_posix()}:{line}"
        for path in sorted(SCRIPTS.rglob("*.py")) if path != HELPER and "__pycache__" not in path.parts
        for line in _bare_questions(ast.parse(path.read_text(encoding="utf-8-sig")))
    ]
    assert found == [], "ask through nexgen_core.keyboard.ask / ask_hidden: " + ", ".join(found)
