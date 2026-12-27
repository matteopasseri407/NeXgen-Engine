"""With the language set to Italian, a person reads Italian: the whole engine is read, not a sample.

Three rules. Every text handed to the catalog has its Italian. A text a person reads (printed, shown in `--help`,
collected into a report) goes through the catalog. The messages inside raised errors are still partly English: each
file has the number it had when this was written, so one more fails, and translating some lowers the number.

The tools only whoever maintains the engine runs are left out, by name.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import alerts, i18n  # noqa: E402

#: Run by whoever maintains the engine or by CI, never by a person who installed it.
MAINTAINER = re.compile(
    r"^(check_engine|ci_shards|codebase_map|discipline|e2e_install|release_packages|smoke)\.py$"
    r"|^nexgen_core/(discipline/|lanes\.py|release|heavy_slots\.py|tools/ruff_baseline|tools/required_rules)")
#: Lines of the gate's own log file, which stays English like every log.
LOG_LINES = ("{}: not started, the video card is busy",)
#: A product's name is not translated.
NAMES = ("Claude Code",)
#: Two words in a row: prose, not an identifier, a flag or a path.
PROSE = re.compile(r"[A-Za-z]{2,},? [A-Za-z]{2,}")
#: A command to type is the same in every language.
COMMAND = re.compile(r"^(nexgen|git|orca|schtasks) ")


def modules():
    for path in sorted(SCRIPTS_DIR.rglob("*.py")):
        if "locales" not in path.parts and "__pycache__" not in path.parts and "egg-info" not in str(path):
            yield path.relative_to(SCRIPTS_DIR).as_posix(), ast.parse(path.read_text(encoding="utf-8"))


def texts(node):
    """The literal texts this expression can turn into; an f-string's fields read as `{}`."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.JoinedStr):
        yield "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    elif isinstance(node, ast.BinOp):
        yield from texts(node.left)
        yield from texts(node.right)
    elif isinstance(node, ast.IfExp):
        yield from texts(node.body)
        yield from texts(node.orelse)


def prose(node):
    for text in texts(node):
        if PROSE.search(text) and not COMMAND.match(text) and not text.startswith(LOG_LINES) and text not in NAMES:
            yield text


def called(node: ast.Call) -> str:
    return getattr(node.func, "id", getattr(node.func, "attr", ""))


def shown(node: ast.Call):
    """The arguments of this call that a person reads as they are."""
    name = called(node)
    if name in ("print", "output", "CheckOutcome"):
        yield from node.args
    elif name == "append" and len(node.args) == 1:
        yield node.args[0]
    elif name.startswith("add_") or name == "ArgumentParser":
        yield from (k.value for k in node.keywords if k.arg in ("help", "description", "epilog"))


def test_every_text_given_to_the_catalog_has_its_italian():
    catalog = i18n._load_catalog("it")
    missing = []
    for name, tree in modules():
        aliases = {"t"} | {a.asname for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
                           and (n.module or "").endswith("i18n") for a in n.names if a.name == "t" and a.asname}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and called(node) in aliases and node.args:
                first = node.args[0]
                options = [first.body, first.orelse] if isinstance(first, ast.IfExp) else [first]
                missing += [f"{name}:{node.lineno}: {option.value}" for option in options
                            if isinstance(option, ast.Constant) and isinstance(option.value, str)
                            and re.search("[A-Za-z]{3}", option.value) and option.value not in catalog]
    for alert in alerts.catalog().values():
        missing += [text for text in (alert.title, alert.message) if text not in catalog]
    assert not missing, f"{len(missing)} without Italian:\n" + "\n".join(missing)


def test_no_text_a_person_reads_is_written_outside_the_catalog():
    found = [f"{name}:{node.lineno}: {text[:90]}" for name, tree in modules() if not MAINTAINER.search(name)
             for node in ast.walk(tree) if isinstance(node, ast.Call)
             for arg in shown(node) for text in prose(arg)]
    assert not found, f"{len(found)} outside the catalog:\n" + "\n".join(found)


#: Raised messages still written in English, per file. Lower a number when you translate; never raise one.
ENGLISH_ERRORS: dict[str, int] = {
    "nexgen_core/config.py": 15, "nexgen_core/deploy/probe.py": 6, "nexgen_core/folder_users.py": 2,
    "nexgen_core/folder_users_windows.py": 3, "nexgen_core/git_ops_remote.py": 3, "nexgen_core/jsonc.py": 17,
    "nexgen_core/keyboard.py": 2, "nexgen_core/manifest_repairs.py": 1, "nexgen_core/mcp_render/__init__.py": 2,
    "nexgen_core/mcp_render/antigravity.py": 2, "nexgen_core/mcp_render/claude.py": 1,
    "nexgen_core/mcp_render/claude_desktop.py": 1, "nexgen_core/mcp_render/codex.py": 6,
    "nexgen_core/mcp_render/dsh.py": 4, "nexgen_core/mcp_render/openclaw.py": 2,
    "nexgen_core/mcp_render/opencode.py": 6, "nexgen_core/mcp_stdio.py": 4, "nexgen_core/memory/serve.py": 2,
    "nexgen_core/module_install.py": 1, "nexgen_core/module_models.py": 21, "nexgen_core/modules.py": 19,
    "nexgen_core/paths.py": 1, "nexgen_core/process_activity.py": 1, "nexgen_core/process_table.py": 2,
    "nexgen_core/processes.py": 1, "nexgen_core/renderer_adopt_readers.py": 6, "nexgen_core/roles.py": 1,
    "nexgen_core/runtime.py": 6, "nexgen_core/runtimes/antigravity.py": 3, "nexgen_core/runtimes/base.py": 2,
    "nexgen_core/runtimes/claude.py": 9, "nexgen_core/runtimes/codex.py": 7, "nexgen_core/runtimes/dsh.py": 1,
    "nexgen_core/runtimes/dsh_hooks.py": 1, "nexgen_core/runtimes/opencode.py": 9, "nexgen_core/scheduler.py": 1,
    "nexgen_core/skill_sources.py": 1, "nexgen_core/stack/secrets.py": 1, "nexgen_core/tools/vault_map.py": 2,
    "nexgen_core/update_channel.py": 20, "nexgen_core/update_channel_ci.py": 5, "nexgen_core/updater_checks.py": 2,
    "nexgen_core/updater_exec.py": 3, "nexgen_core/updater_memory.py": 1, "nexgen_core/updater_merge.py": 3,
    "nexgen_core/updater_pin.py": 4, "nexgen_core/updater_plan.py": 3, "nexgen_core/updater_repo.py": 6,
    "nexgen_core/updater_run.py": 7, "nexgen_core/updater_side.py": 1, "nexgen_core/vault/audit.py": 1,
    "nexgen_core/vault/dream_apply.py": 1, "nexgen_core/vault/dream_config.py": 9, "nexgen_core/vault/runner.py": 3,
    "nexgen_core/worker_trace.py": 1, "nexgen_local/connectors/token_store.py": 6,
}


def test_no_new_english_error_message():
    found: dict[str, int] = {}
    for name, tree in modules():
        if MAINTAINER.search(name):
            continue
        count = sum(1 for node in ast.walk(tree) if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
                    and any(True for arg in node.exc.args for _ in prose(arg)))
        if count:
            found[name] = count
    more = {name: n for name, n in found.items() if n > ENGLISH_ERRORS.get(name, 0)}
    assert not more, f"new English error messages: write them with t(...) and add the Italian: {more}"
    assert found == ENGLISH_ERRORS, f"fewer than recorded, lower the numbers: {found}"
