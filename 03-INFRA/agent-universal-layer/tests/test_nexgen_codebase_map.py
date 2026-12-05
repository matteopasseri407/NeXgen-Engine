"""The codebase map is generated from the AST, and the committed copy matches it."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import codebase_map  # noqa: E402


def test_the_committed_maps_are_in_sync() -> None:
    """A structural change that forgets the map leaves `--check` red."""
    assert codebase_map.main(["--check"]) == 0


def test_a_section_lists_the_files_under_its_directory(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(codebase_map, "ROOT", tmp_path)
    module = tmp_path / "03-INFRA" / "demo" / "module.py"
    module.parent.mkdir(parents=True)
    module.write_text(
        "def run():\n"
        "    return 1\n"
        "\n"
        "\n"
        "class Thing:\n"
        "    pass\n",
        encoding="utf-8",
    )
    doc = (
        "# Map\n\n"
        "## 03-INFRA/demo\n\n"
        "What this section owns.\n\n"
        "- `03-INFRA/demo/gone.py`: `stale` (function, 1)\n\n"
        "## Hot spots\n\n"
        "| callers | symbol |\n"
    )

    rendered = codebase_map.render_doc(doc)

    assert "gone.py" not in rendered
    assert "What this section owns." in rendered
    assert "- `03-INFRA/demo/module.py`: `run` (function, 1), `Thing` (class, 5)" in rendered
    assert "## Hot spots" in rendered


def test_a_nested_section_keeps_its_files_out_of_the_parent(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(codebase_map, "ROOT", tmp_path)
    parent = tmp_path / "03-INFRA" / "demo" / "top.py"
    child = tmp_path / "03-INFRA" / "demo" / "nested" / "deep.py"
    child.parent.mkdir(parents=True)
    parent.write_text("def top():\n    pass\n", encoding="utf-8")
    child.write_text("def deep():\n    pass\n", encoding="utf-8")
    doc = "# Map\n\n## 03-INFRA/demo\n\n## 03-INFRA/demo/nested\n\n"

    rendered = codebase_map.render_doc(doc)
    parent_section, child_section = rendered.split("## 03-INFRA/demo/nested")

    assert "top.py" in parent_section
    assert "deep.py" not in parent_section
    assert "deep.py" in child_section
