"""The pure planning half of a bump moved out of thirdparty_bump: same names, same behavior."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import thirdparty_bump as bump  # noqa: E402
from nexgen_core import thirdparty_bump_plan as plan  # noqa: E402


def test_every_name_is_still_importable_from_thirdparty_bump():
    for name in ("collect_plan", "_target_of", "_replace_in_entries"):
        assert getattr(bump, name) is getattr(plan, name)


def test_verdicts_split_into_auto_batch_and_held_and_a_missing_target_is_always_held():
    with_target = {"what": "a", "target": {"kind": "git-commit"}}
    without = {"what": "b", "target": None}
    auto, batch, held = plan.collect_plan({"auto": [with_target, without, "junk"], "batch": [with_target],
                                           "hold": [with_target, 5]})
    assert auto == [with_target] and batch == [with_target]
    assert held == [without, with_target]
    assert plan.collect_plan({}) == ([], [], [])


def test_a_target_that_is_not_a_dict_reads_as_no_target():
    assert plan._target_of({"target": {"kind": "x"}}) == {"kind": "x"}
    assert plan._target_of({"target": "x"}) == {} and plan._target_of("x") == {} and plan._target_of({}) == {}


def test_a_pin_is_rewritten_only_on_the_approved_entries_own_line():
    sha_old, sha_new = "a" * 40, "b" * 40
    text = (f"skills:\n  one:\n    commit: {sha_old}  # keep\n    deps:\n      rev: {sha_old}\n"
            f"  two:\n    commit: {sha_old}\n")
    out, count = plan._replace_in_entries(text, [("one", "commit")], sha_old, sha_new)
    assert count == 1
    assert f"commit: {sha_new}  # keep" in out and f"rev: {sha_old}" in out and out.endswith(f"commit: {sha_old}\n")
    token_text = "servers:\n  s:\n    args: [\"-y\", \"pkg@1.0.0\", \"otherpkg@1.0.0\"]\n"
    out, count = plan._replace_in_entries(token_text, [("s", None)], "pkg@1.0.0", "pkg@1.0.1")
    assert count == 1 and "pkg@1.0.1" in out and "otherpkg@1.0.0" in out
