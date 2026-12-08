"""The codebase map is generated from the AST on demand; only its hand-written part is committed."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import codebase_map  # noqa: E402


def test_the_committed_maps_hold_no_generated_rows() -> None:
    """Committed rows are what made unrelated branches conflict or leave the map stale."""
    assert codebase_map.main(["--check"]) == 0


@pytest.mark.parametrize("doc", codebase_map.DOCS, ids=("en", "it"))
def test_every_section_of_a_committed_map_names_a_directory(doc) -> None:
    """A moved directory leaves its section printing nothing, with no row left to give it away."""
    sections = codebase_map._section_names(doc.read_text(encoding="utf-8").splitlines())
    assert sections
    assert [section for section in sections if not (codebase_map.ROOT / section).is_dir()] == []


def _fake_repository(tmp_path, monkeypatch, template: str):
    """A one-module tree whose committed map is `template`."""
    module = tmp_path / "03-INFRA" / "demo" / "module.py"
    module.parent.mkdir(parents=True)
    module.write_text("def run():\n    return 1\n", encoding="utf-8")
    doc = tmp_path / "map.md"
    doc.write_text(template, encoding="utf-8")
    monkeypatch.setattr(codebase_map, "ROOT", tmp_path)
    monkeypatch.setattr(codebase_map, "DOCS", (doc, tmp_path / "missing.md"))
    return module, doc


def test_the_map_is_printed_current_and_writes_nothing(tmp_path, monkeypatch, capsysbinary) -> None:
    module, doc = _fake_repository(tmp_path, monkeypatch, "# Map \U0001F1EE\n\n## 03-INFRA/demo\n")
    assert codebase_map.main([]) == 0
    assert b"`run` (function, 1)" in capsysbinary.readouterr().out
    module.write_text("\n\ndef walk():\n    return 1\n", encoding="utf-8")
    assert codebase_map.main([]) == 0
    assert b"`walk` (function, 3)" in capsysbinary.readouterr().out
    assert doc.read_text(encoding="utf-8") == "# Map \U0001F1EE\n\n## 03-INFRA/demo\n"
    assert codebase_map.main(["--check"]) == 0, "a changed source does not make the committed map stale"


def test_check_refuses_a_map_with_committed_rows(tmp_path, monkeypatch, capsys) -> None:
    _fake_repository(tmp_path, monkeypatch, "## 03-INFRA/demo\n\n- `03-INFRA/demo/module.py`: `run` (function, 1)\n")
    assert codebase_map.main(["--check"]) == 1
    assert "map.md" in capsys.readouterr().err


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
