"""The guardian's scope and shape helpers live in thirdparty_guard_scope and stay importable from thirdparty_guard.

A mechanical move: the same objects must answer from both paths, and the pure
helpers must keep answering what they answered before.
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import thirdparty_guard as guard  # noqa: E402
from nexgen_core import thirdparty_guard_scope as scope_mod  # noqa: E402

MOVED = (
    "AUTO", "BATCH", "HOLD", "SCRIPT_SUFFIXES", "PROSE_SUFFIXES", "HOOK_NAMES",
    "APPROVED_MODE", "SYMLINK_MODE", "GITLINK_MODE", "BATCH_MAX_FILES", "BATCH_MAX_LINES",
    "_normalized_scope", "_scope_pathspec", "_in_scope", "_empty_scope_verdict",
    "_added_file_violation", "_parse_name_status_z",
)


def test_moved_names_are_the_same_objects() -> None:
    for name in MOVED:
        assert getattr(guard, name) is getattr(scope_mod, name), name


def test_scope_helpers_answer_as_before() -> None:
    assert guard._normalized_scope(".\\skills\\demo/ ") == "skills/demo"
    assert guard._scope_pathspec(".") == []
    assert guard._scope_pathspec("a") == ["--", ":(literal)a"]
    assert guard._in_scope("skills/demo/SKILL.md", "skills/demo")
    assert not guard._in_scope("skills/other/x", "skills/demo")
    assert guard._empty_scope_verdict([], "x")[0] == guard.AUTO
    assert guard._empty_scope_verdict([("M", "y")], "x")[0] == guard.HOLD
    assert guard._added_file_violation("a/run.sh")[0].startswith("new script added")
    assert guard._added_file_violation("a/hooks.json")[0].startswith("new hook wiring")
    assert guard._added_file_violation("a/readme.md") is None
    assert guard._parse_name_status_z("M\0a\0R100\0old\0new\0") == [("M", "a"), ("R100", "new")]
