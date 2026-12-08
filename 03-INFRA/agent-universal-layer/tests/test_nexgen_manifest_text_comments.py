"""An entry with a comment beside its key is still the entry, and an edit keeps the comments."""
from __future__ import annotations

import yaml

from nexgen_core.manifest_text import set_entry_flag, set_entry_list

TEXT = (
    "spaces:\n"
    "  common:      # the company brain\n"
    "    nodes: [office-1]   # only these\n"
    "  # about the next one\n"
    "  other:\n"
    "    nodes: []\n"
)


def test_a_commented_key_line_is_found_and_both_comments_survive():
    new = set_entry_list(TEXT, "common", "nodes", ["office-1", "office-2"], quote=False)

    assert new is not None
    assert "  common:      # the company brain\n" in new
    assert "    nodes: [office-1, office-2]  # only these\n" in new


def test_a_new_field_goes_inside_the_entry_not_after_the_next_entrys_comment():
    new = set_entry_list(TEXT, "common", "read_only_nodes", ["yes"], quote=False)

    assert new.index("read_only_nodes") < new.index("# about the next one")
    assert yaml.safe_load(new)["spaces"]["common"]["read_only_nodes"] == ["yes"]


def test_a_switch_keeps_the_comment_written_beside_it():
    text = "servers:\n  one:\n    lazy: true   # heavy\n"

    assert "    lazy: false  # heavy\n" in set_entry_flag(text, "one", "lazy", False)
