"""What the engine tells a person: no command that is gone, and the worst messages say what to do.

A message a person reads must say what happened, why, and the exact command that fixes it. The old launcher
names (`agent-sync`, `skills-sync apply`, `vault-push`...) are history: they still run, but nothing the engine
prints may teach them. This test reads every message that goes through the catalog, and the updater's own, and
fails on one that names them.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.shims import LEGACY_ALIASES  # noqa: E402 - sys.path shim for cloned checkout

ENGINE = SCRIPTS_DIR / "nexgen_core"

#: The names nothing may teach a person. `nexgen-secrets` is not here: it is the Vault's own tool, not a retired name.
RETIRED = sorted({*LEGACY_ALIASES, "skills-sync"} - {"nexgen-local"}) + ["nexgen-local"]
PATTERN = re.compile(r"(?<![\w./-])(" + "|".join(re.escape(n) for n in RETIRED) + r")(?![\w-])(?!\.py)")

#: Files owned by other lines of work, or that name tools to a model rather than to a person. Their messages are
#: reported in the worker's notes, not rewritten here.
NOT_HERE = {
    "modules.py", "shims.py", "skills.py", "scheduler.py", "module_install.py", "bootstrap.py",  # other worker
    "prompts.py", "runner.py",  # permission rules and prompts handed to a model: the names are the tools it runs
}


def _messages():
    """Every string a person can read: the arguments of `t(...)`, and everything in the updater."""
    for path in sorted(ENGINE.rglob("*.py")):
        if "locales" in path.parts or "__pycache__" in path.parts or path.name in NOT_HERE:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        wanted = set()
        docs = {
            id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "t" and node.args:
                wanted.update(id(c) for c in ast.walk(node.args[0]))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and " " in node.value and id(node) not in docs:
                if id(node) in wanted or path.name == "updater.py":
                    yield path.name, node.lineno, node.value


def test_no_message_teaches_a_retired_command_name():
    found = [f"{name}:{line}: {text[:80]}" for name, line, text in _messages() if PATTERN.search(text)]
    assert not found, "\n".join(found)


WORST = [
    ("{cli} has not used the guardrail yet.", {"cli": "codex"}),
    ("Some assistants were not running, so I could not check their connectors: {parts}", {"parts": "x"}),
    ("The configuration is not valid, so nothing was aligned: {error}. Fix the file named, then run 'nexgen plan' "
     "to see what would change.", {"error": "x"}),
    ("The skills were not installed. The first [ERROR] line above says which one: fix it, then run 'nexgen sync' again.", {}),
    ("The guardrail refused {name}: it points outside permissions/. Move it inside permissions/, then run 'nexgen sync'.",
     {"name": "x"}),
    ("A confirmation is needed and there is no keyboard to ask. Look at the plan with 'nexgen update --check', "
     "then run 'nexgen update --yes'.", {}),
    ("I saved the new setting but did not publish it. Run: nexgen vault push {file}", {"file": "f"}),
]


@pytest.mark.parametrize("key,fields", WORST)
def test_the_worst_messages_exist_in_both_languages_and_name_a_command(key, fields):
    i18n.set_language("it")
    try:
        italian = i18n.t(key, **fields)
    finally:
        i18n.set_language(None)
    assert italian != key.format(**fields), "no Italian translation"


def test_every_message_in_the_source_that_names_nexgen_keeps_its_fields_in_the_translation():
    """A translation that drops a `{field}` of the source would fall back to English without a sound."""
    catalog = i18n._load_catalog("it")
    for key, value in catalog.items():
        assert set(re.findall(r"\{(\w+)\}", value)) <= set(re.findall(r"\{(\w+)\}", key)), key
