#!/usr/bin/env python3
"""Run one part of the engine's tests, so a slow runner can take the suite in pieces at the same time.

One job: split the test files into `--of` stable parts of about the same size, prove that together they are
every file exactly once, and run part `--part`. Size on disk stands in for duration: rough, nothing to keep.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from collections import Counter
from pathlib import Path

from nexgen_core.processes import no_window_kwargs

TESTS = Path(__file__).resolve().parents[1] / "agent-universal-layer" / "tests"


def every_file(tests: Path = TESTS) -> list[Path]:
    """What pytest itself would collect from: the whole list the parts are compared against."""
    return sorted({*tests.rglob("test_*.py"), *tests.rglob("*_test.py")})


def split(files: list[Path], parts: int) -> list[list[Path]]:
    """Largest file first, each to the lightest part; the same files always give the same parts."""
    shards: list[list[Path]] = [[] for _ in range(parts)]
    weight = [0] * parts
    for path in sorted(files, key=lambda p: (-p.stat().st_size, p.as_posix())):
        lightest = weight.index(min(weight))
        shards[lightest].append(path)
        weight[lightest] += path.stat().st_size
    return [sorted(shard) for shard in shards]


def problems(shards: list[list[Path]], files: list[Path]) -> list[str]:
    seen = Counter(path for shard in shards for path in shard)
    return ([f"in no part: {path}" for path in files if path not in seen]
            + [f"in more than one part: {path}" for path, times in seen.items() if times > 1]
            + [f"not a test file: {path}" for path in seen if path not in set(files)])


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", type=int, required=True)
    parser.add_argument("--of", type=int, required=True, dest="parts")
    args = parser.parse_args(argv)
    if not 1 <= args.part <= args.parts:
        parser.error("--part counts from 1 to --of")
    files = every_file()
    shards = split(files, args.parts)
    wrong = problems(shards, files)
    if wrong or not shards[args.part - 1]:
        print("\n".join(wrong) or "this part is empty", file=sys.stderr)
        return 1
    names = [path.relative_to(TESTS).as_posix() for path in shards[args.part - 1]]
    print(f"part {args.part} of {args.parts}: {len(names)} of {len(files)} test files", flush=True)
    return subprocess.run([sys.executable, "-m", "pytest", "-q", *names], cwd=TESTS, check=False,
                          **no_window_kwargs()).returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
