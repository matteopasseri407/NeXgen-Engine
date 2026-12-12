"""The one reader of spaces.yaml: the access rule, and errors that name the line and the remedy."""
from __future__ import annotations

import pytest
from spaces_fixtures import EXAMPLE

from nexgen_core.spaces import SpacesError, env_names, parse

GOOD = EXAMPLE.read_text(encoding="utf-8")


def test_the_shipped_example_gives_each_computer_exactly_its_spaces():
    registry = parse(GOOD)

    assert registry.access("office-1") == {"common": "write", "administration": "write"}
    assert registry.access("office-2") == {"common": "write", "administration": "read"}
    assert registry.access("design-1") == {"common": "write", "administration": "read", "client-nda": "write"}
    assert registry.access("laptop-9") == {"common": "write"}
    # Windows prints its name in capitals, macOS adds a domain: the same computer.
    assert registry.access("OFFICE-1.local") == registry.access("office-1")


def test_the_company_space_keeps_the_variable_names_an_installation_already_has():
    assert env_names("common") == ("VAULT_LIBRARY_URL", "VAULT_LIBRARY_TOKEN")
    assert env_names("client-nda") == ("VAULT_CLIENT_NDA_URL", "VAULT_CLIENT_NDA_TOKEN")


def test_a_space_listed_read_only_wins_over_all_and_a_role_wins_over_all():
    text = GOOD.replace("    nodes: all                 # every computer, or a list\n",
                        "    nodes: all\n    read_only_nodes: [laptop-9]\n")
    text = text.replace("      write: [client-nda]", "      write: [client-nda]").replace(
        "      read: [administration]", "      read: [administration, common]")
    registry = parse(text)

    assert registry.access("laptop-9")["common"] == "read"
    assert registry.access("design-1")["common"] == "read"


def test_two_roles_union_grants_and_the_higher_space_level_wins():
    text = GOOD.replace("  design-1: project-lead", "  design-1: [project-lead, auditor]")
    text = text.replace("roles:\n", "roles:\n  auditor:\n    spaces:\n      write: [administration]\n    mcp: [vault-library, audit-tool]\n    skills: [audit-skill]\n")
    registry = parse(text)

    assert registry.access("design-1") == {
        "common": "write", "administration": "write", "client-nda": "write"}
    assert {role.name for role in registry.roles_of("design-1")} == {"project-lead", "auditor"}


@pytest.mark.parametrize(("old", "new", "line", "words"), [
    ("    port: 8788\n", "    port: eight\n", "line 18", "needs a port number"),
    ("    port: 8788\n", "    port: 8787\n", "line 18", "have the same port"),
    ("    read_only_nodes: [office-2]", "    read_only_node: [office-2]", "line 20", "unknown key 'read_only_node'"),
    ("  design-1: project-lead", "  design-1: boss", "line 40", "unknown role 'boss'"),
    ("      write: [client-nda]", "      write: [payroll]", "line 33", "unknown space 'payroll'"),
    ("  client-nda:\n", "  administration:\n", "line 21", "written twice"),
    ("    title: Administration\n", "", "line 14", "has no 'title'"),
])
def test_what_is_wrong_is_named_with_its_line_and_a_remedy(old, new, line, words):
    assert old in GOOD
    with pytest.raises(SpacesError) as error:
        parse(GOOD.replace(old, new, 1))

    assert words in str(error.value) and line in str(error.value)
    assert all(problem.remedy for problem in error.value.problems)


def test_text_that_is_not_yaml_names_the_line():
    with pytest.raises(SpacesError) as error:
        parse("spaces:\n  common:\n   title: [unclosed\n")

    assert "not valid YAML" in str(error.value) and error.value.problems[0].line >= 3
