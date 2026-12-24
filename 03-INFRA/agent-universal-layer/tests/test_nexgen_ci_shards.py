"""The parts of the split suite are every test file exactly once, and a hole or a double is named."""
from __future__ import annotations

import ci_shards
import pytest


@pytest.mark.parametrize("parts", [1, 4])
def test_the_parts_together_are_every_test_file_once(parts):
    files = ci_shards.every_file()
    shards = ci_shards.split(files, parts)
    assert sorted(path for shard in shards for path in shard) == files
    assert ci_shards.problems(shards, files) == []
    assert shards == ci_shards.split(list(reversed(files)), parts)
    sizes = [sum(path.stat().st_size for path in shard) for shard in shards]
    assert max(sizes) - min(sizes) <= max(path.stat().st_size for path in files)


def test_a_lost_or_doubled_file_is_named(tmp_path):
    one, two = tmp_path / "test_one.py", tmp_path / "test_two.py"
    assert [line.split(":")[0] for line in ci_shards.problems([[one], [one]], [one, two])] == [
        "in no part", "in more than one part"]


def test_a_part_runs_only_its_own_files(monkeypatch, tmp_path):
    for name in ("test_a.py", "test_b.py"):
        (tmp_path / name).write_text("x" * 10, encoding="utf-8")
    ran = []
    monkeypatch.setattr(ci_shards, "TESTS", tmp_path)
    monkeypatch.setattr(ci_shards, "every_file", lambda: sorted(tmp_path.glob("test_*.py")))
    monkeypatch.setattr(ci_shards.subprocess, "run",
                        lambda command, **kwargs: ran.append(command[4:]) or type("Done", (), {"returncode": 3}))
    assert ci_shards.main(["--part", "2", "--of", "2"]) == 3
    assert ran == [["test_b.py"]]
