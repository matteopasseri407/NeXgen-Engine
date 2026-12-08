"""Add or take one model out of the person's declaration file, leaving every other line as it is.

One job: produce the new text of `local-models.yaml`. The file is hand-written and commented, so it is
edited by lines at the positions the YAML reader gives, never dumped again whole; the result is read
back and must hold exactly the expected models, else nothing is written and the person is told to edit
it. The writer is `files.write_text_if_changed`, which keeps a backup.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from nexgen_core.files import write_text_if_changed
from nexgen_core.i18n import t

from .models_config import ModelsConfigError

HEADER = "# Local models of this machine. One file per machine, never committed. See docs/local-models.md.\n"


def _models_node(text: str) -> yaml.SequenceNode | None:
    """The `models` list as the reader sees it, with the line each item starts on."""
    root = yaml.compose(text)
    if not isinstance(root, yaml.MappingNode):
        return None
    return next((value for key, value in root.value
                 if key.value == "models" and isinstance(value, yaml.SequenceNode)), None)


def _block(row: dict, indent: int) -> list[str]:
    dumped = yaml.safe_dump([row], sort_keys=False, allow_unicode=True, default_flow_style=False, width=1000)
    return [" " * indent + line for line in dumped.splitlines(keepends=True)]


def _end_of_item(lines: list[str], start: int, column: int) -> int:
    """The line after the item that starts at `start`: the first one written at its dash or to its left."""
    index = start + 1
    last_content = index
    while index < len(lines):
        stripped = lines[index].strip()
        if stripped and not stripped.startswith("#"):
            if len(lines[index]) - len(lines[index].lstrip()) <= column:
                break
            last_content = index + 1
        index += 1
    return last_content


def _items(text: str) -> list[tuple[int, int]]:
    """(first line, dash column) of every item of a block-style `models` list."""
    node = _models_node(text)
    if node is None or node.flow_style:
        return []
    lines = text.splitlines()
    return [(item.start_mark.line, len(lines[item.start_mark.line]) - len(lines[item.start_mark.line].lstrip()))
            for item in node.value]


def appended(text: str, row: dict) -> str:
    """The file's text with `row` as its last model."""
    items = _items(text)
    if not items:
        node = _models_node(text)
        if node is None and not text.strip():
            return HEADER + "models:\n" + "".join(_block(row, 2))
        if node is None or node.value:
            return text
        lines = text.splitlines(keepends=True)
        line = node.start_mark.line
        lines[line:node.end_mark.line + 1] = ["models:\n", *_block(row, 2)]
        return "".join(lines)
    lines = (text if text.endswith("\n") else text + "\n").splitlines(keepends=True)
    start, column = items[-1]
    end = _end_of_item(lines, start, column)
    return "".join(lines[:end] + _block(row, column) + lines[end:])


def without(text: str, index: int) -> str:
    """The file's text without the model at `index`."""
    items = _items(text)
    if index >= len(items):
        return text
    lines = text.splitlines(keepends=True)
    start, column = items[index]
    lines[start:_end_of_item(lines, start, column)] = []
    result = "".join(lines)
    return result.replace("models:", "models: []", 1) if len(items) == 1 else result


def save(path: Path, text: str, expected_names: list[str]) -> None:
    """Write the new text, only after reading back exactly the expected models from it."""
    document = yaml.safe_load(text)
    rows = document.get("models") if isinstance(document, dict) else None
    names = [row.get("name") for row in rows] if isinstance(rows, list) else None
    if names != expected_names:
        raise ModelsConfigError(
            "cannot_edit", t("{path} is laid out in a way nexgen will not rewrite: edit it by hand", path=path))
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_if_changed(path, text, keep=3)
