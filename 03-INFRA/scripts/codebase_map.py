#!/usr/bin/env python3
"""Print the codebase map: the committed prose plus one outline row per file, from the AST.

One job: give a one-line-per-file outline true to the source without asking a
code-intel server. `docs/codebase-map.md` (and the Italian twin) commit only the
hand-written part, the sections and the hot-spot table. The rows are never
committed: they changed with almost every edit, so two branches touching
different code conflicted there, or merged cleanly into a stale map.

Usage:
    python 03-INFRA/scripts/codebase_map.py              # print the map
    python 03-INFRA/scripts/codebase_map.py --lang it    # in Italian
    python 03-INFRA/scripts/codebase_map.py --check      # exit 1 if rows were committed
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = (ROOT / "docs" / "codebase-map.md", ROOT / "docs" / "it" / "codebase-map.md")
SECTION_PREFIX = "## "
ROW_PREFIX = "- `03-INFRA/"


def _definitions(path: Path) -> str:
    """The file's top-level definitions as `name (kind, line)`, or the empty marker."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.append(f"`{node.name}` (function, {node.lineno})")
        elif isinstance(node, ast.ClassDef):
            found.append(f"`{node.name}` (class, {node.lineno})")
    return ", ".join(found) if found else "(no top-level definitions)"


def _files_for(section: str, sections: tuple[str, ...]) -> list[Path]:
    """Every .py under the section, excluding subdirectories that own a section themselves."""
    base = ROOT / section
    if not base.is_dir():
        return []
    nested = tuple(other for other in sections if other != section and other.startswith(section + "/"))
    files: list[Path] = []
    for path in base.rglob("*.py"):
        if any(part in {"__pycache__", ".venv", "node_modules"} for part in path.parts):
            continue
        rel = path.relative_to(ROOT).as_posix()
        if any(rel.startswith(directory + "/") for directory in nested):
            continue
        files.append(path)
    return sorted(files, key=lambda p: p.relative_to(ROOT).as_posix())


def _section_names(lines: list[str]) -> tuple[str, ...]:
    return tuple(line[len(SECTION_PREFIX):].strip() for line in lines
                 if line.startswith(SECTION_PREFIX) and line[len(SECTION_PREFIX):].startswith("03-INFRA/"))


def render_doc(text: str) -> str:
    """The same document with every directory section's row block regenerated."""
    lines = text.splitlines()
    sections = _section_names(lines)
    out: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        out.append(line)
        if not (line.startswith(SECTION_PREFIX) and line[len(SECTION_PREFIX):].startswith("03-INFRA/")):
            index += 1
            continue

        section = line[len(SECTION_PREFIX):].strip()
        index += 1
        body: list[str] = []
        while index < len(lines) and not lines[index].startswith(SECTION_PREFIX):
            body.append(lines[index])
            index += 1
        # keep the prose, drop the old rows, append the fresh block
        kept = [entry for entry in body if not entry.startswith(ROW_PREFIX)]
        while kept and kept[-1] == "":
            kept.pop()
        out.extend(kept)
        out.append("")
        for path in _files_for(section, sections):
            rel = path.relative_to(ROOT).as_posix()
            out.append(f"- `{rel}`: {_definitions(path)}")
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def _committed_rows() -> int:
    """1 when a committed document carries generated rows again (an old branch merged back)."""
    found = [doc for doc in DOCS if doc.is_file()
             and any(line.startswith(ROW_PREFIX) for line in doc.read_text(encoding="utf-8").splitlines())]
    for doc in found:
        print(f"generated rows committed: {doc.relative_to(ROOT).as_posix()}", file=sys.stderr)
    if found:
        print(f"Delete the lines starting with '{ROW_PREFIX}': this script prints them on demand.", file=sys.stderr)
    return 1 if found else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print the codebase map, outlines generated from the AST")
    parser.add_argument("--lang", choices=("en", "it"), default="en", help="language of the prose")
    parser.add_argument("--check", action="store_true", help="exit 1 when a committed document carries rows")
    args = parser.parse_args(argv)
    if args.check:
        return _committed_rows()
    doc = DOCS[("en", "it").index(args.lang)]
    # Bytes, not print: the prose has characters a Windows console code page cannot encode.
    sys.stdout.buffer.write(render_doc(doc.read_text(encoding="utf-8")).encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
