#!/usr/bin/env python3
"""Regenerate the file outlines of `docs/codebase-map.md` (and the Italian twin) from the AST.

One job: keep the one-line-per-file outline true to the source without asking a
code-intel server. The document's prose, its hot-spot table and its sections
survive; only the `- path: ...` rows are rewritten, from the files that are
actually under each section's directory.

Usage:
    python 03-INFRA/scripts/codebase_map.py            # rewrite both docs
    python 03-INFRA/scripts/codebase_map.py --check    # exit 1 if they drifted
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Regenerate the codebase map outlines from the AST")
    parser.add_argument("--check", action="store_true", help="exit 1 when a document is stale, write nothing")
    args = parser.parse_args(argv)

    stale = 0
    for doc in DOCS:
        if not doc.is_file():
            continue
        before = doc.read_text(encoding="utf-8")
        after = render_doc(before)
        if before == after:
            continue
        stale += 1
        if args.check:
            print(f"stale: {doc.relative_to(ROOT)}", file=sys.stderr)
        else:
            newline = "\r\n" if "\r\n" in before else "\n"
            doc.write_text(after.replace("\n", newline), encoding="utf-8", newline="")
            print(f"updated: {doc.relative_to(ROOT)}")
    if args.check and stale:
        print("Run: python 03-INFRA/scripts/codebase_map.py", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
