"""What `nexgen doctor --fix` repairs in the person's two manifests after a release retired or added something.

One job: text edits that make the manifests match the installed engine, nothing else. Engine skills the manifest
does not declare are added with the block of the example. The retired assistants are taken
out of `targets` and `lazy_targets` lines, and the rows of `origin: engine` skills the installed engine no longer
ships are taken out of the skills manifest. A line keeps its comments, its order and its spelling; a file that would
not load after the edit is left as it was. `dry_run` returns the same list and writes nothing.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from nexgen_core import config
from nexgen_core.config import load_mcp_manifest, load_skills_manifest
from nexgen_core.paths import mcp_manifest, skills_manifest

_KEYS = ("targets", "lazy_targets")
_FLOW = re.compile(r"^(?P<head>\s*(?:-\s+)?(?P<key>targets|lazy_targets):\s*)\[(?P<body>[^\]\n]*)\](?P<tail>.*)$")
_BLOCK_KEY = re.compile(r"^(?P<indent>\s*)(?P<key>targets|lazy_targets):\s*(?:#.*)?$")
_ITEM = re.compile(r"^(?P<indent>\s*)-\s+[\"']?(?P<name>[\w.-]+)[\"']?\s*(?:#.*)?$")


def _name(item: str) -> str:
    return item.strip().strip("\"'")


def strip_retired_targets(text: str) -> tuple[str, list[dict[str, Any]]]:
    """The text without the retired names on target lines, and one record per line that changed."""
    lines = text.splitlines(keepends=True)
    edits: list[dict[str, Any]] = []
    index = 0
    while index < len(lines):
        raw = lines[index]
        body = raw.rstrip("\r\n")
        ending = raw[len(body):]
        flow = _FLOW.match(body)
        if flow:
            items = [item for item in flow.group("body").split(",") if item.strip()]
            kept = [item for item in items if _name(item) not in config.RETIRED_TARGETS]
            if len(kept) != len(items):
                removed = [_name(item) for item in items if _name(item) in config.RETIRED_TARGETS]
                lines[index] = f"{flow.group('head')}[{', '.join(item.strip() for item in kept)}]{flow.group('tail')}{ending}"
                edits.append({"line": index + 1, "key": flow.group("key"), "removed": removed})
        else:
            block = _BLOCK_KEY.match(body)
            if block:
                removed, stop = [], index + 1
                while stop < len(lines):
                    item = _ITEM.match(lines[stop].rstrip("\r\n"))
                    if item is None or len(item.group("indent")) < len(block.group("indent")):
                        break
                    if item.group("name") in config.RETIRED_TARGETS:
                        removed.append(item.group("name"))
                        lines[stop] = ""
                    stop += 1
                if removed:
                    edits.append({"line": index + 1, "key": block.group("key"), "removed": removed})
                index = stop
                continue
        index += 1
    return "".join(lines), edits


def _write_checked(path: Path, new_text: str, loader) -> None:
    """Back the file up, write the candidate, and keep the old file when the new one would not load."""
    from nexgen_core.files import atomic_write_text, backup_file

    candidate = path.with_name(f"{path.name}.repair.candidate")
    atomic_write_text(candidate, new_text, newline="")
    try:
        loader(candidate)
    except Exception:
        candidate.unlink(missing_ok=True)
        raise
    backup_file(path, tag="doctor-fix")
    candidate.replace(path)


def repair_retired_targets(vault_data: Path, *, dry_run: bool) -> list[dict[str, Any]]:
    """Removes the retired target names (`config.RETIRED_TARGETS`, read when it runs) from both manifests; returns `{file, line, key, removed}` per line."""
    done: list[dict[str, Any]] = []
    for path, label, loader in (
        (mcp_manifest(vault_data), "mcp/manifest.yaml", load_mcp_manifest),
        (skills_manifest(vault_data), "skills/skills.manifest.yaml", load_skills_manifest),
    ):
        if not path.is_file():
            continue
        text = path.read_bytes().decode("utf-8")
        new_text, edits = strip_retired_targets(text)
        if not edits:
            continue
        if not dry_run:
            try:
                _write_checked(path, new_text, loader)
            except Exception:  # noqa: BLE001, S112  # nexgen: allow reason="one manifest that cannot be repaired must not stop the other; its retired lines stay listed by the doctor"
                continue
        done.extend({"file": label, **edit} for edit in edits)
    return done


def repair_retired_skill_rows(vault_data: Path, engine_root: Path, *, dry_run: bool) -> list[dict[str, Any]]:
    """Removes the rows of `origin: engine` skills the installed engine no longer ships."""
    from nexgen_core.manifest_text import delete_entry
    from nexgen_core.skill_manifest import retired_engine_entries

    path = skills_manifest(vault_data)
    if not path.is_file():
        return []
    names = sorted(retired_engine_entries(vault_data, engine_root))
    text = path.read_bytes().decode("utf-8")
    done: list[dict[str, Any]] = []
    for name in names:
        new_text = delete_entry(text, name)
        if new_text is not None:
            text = new_text
            done.append({"file": "skills/skills.manifest.yaml", "name": name})
    if done and not dry_run:
        try:
            _write_checked(path, text, load_skills_manifest)
        except Exception:  # noqa: BLE001  # nexgen: allow reason="the manifest stays as it was and the doctor goes on describing it"
            return []
    return done


def _with_rows(text: str, rows: str) -> str:
    """The manifest text with `rows` at the end of its `skills:` map; every existing byte stays."""
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += newline
    start = next((i for i, line in enumerate(lines) if re.match(r"^skills:\s*(\{\s*\})?\s*(#.*)?$", line.rstrip("\r\n"))), None)
    if start is None:
        lines.append(f"skills:{newline}")
        start = len(lines) - 1
    lines[start] = re.sub(r"^skills:\s*\{\s*\}", "skills:", lines[start])
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^[^\s#]", lines[i])), len(lines))
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].startswith("#")):
        end -= 1
    return "".join(lines[:end]) + newline + rows.replace("\n", newline) + "".join(lines[end:])


def add_missing_engine_skills(vault_data: Path, engine_root: Path, *, dry_run: bool) -> list[dict[str, Any]]:
    """Adds the engine skills the manifest does not declare, with the targets the example gives them."""
    from nexgen_core.checks.engine_skill_declarations import missing_engine_skills

    path = skills_manifest(vault_data)
    missing = missing_engine_skills(vault_data, engine_root)
    if not missing:
        return []
    if not dry_run:
        def declares_them(candidate: Path) -> None:
            lacking = set(missing) - set(load_skills_manifest(candidate).get("skills") or {})
            if lacking:
                raise ValueError(f"rows not read back: {sorted(lacking)}")

        try:
            _write_checked(path, _with_rows(path.read_bytes().decode("utf-8"), "\n".join(missing.values())), declares_them)
        except Exception:  # noqa: BLE001  # nexgen: allow reason="the manifest stays as it was and the doctor goes on naming the missing skills"
            return []
    return [{"file": "skills/skills.manifest.yaml", "added": name} for name in missing]
