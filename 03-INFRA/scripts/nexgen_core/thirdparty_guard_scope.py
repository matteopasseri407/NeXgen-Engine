"""The guardian's vocabulary and its pure scope and shape helpers.

Moved out of thirdparty_guard with no change of behavior: the three verdicts,
the suffix and mode tables, and the functions that read a manifest scope or a
`git diff --name-status -z` listing. thirdparty_guard re-exports every name.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.i18n import t

#: Tiers of trust, weakest first. Anything unlisted is HOLD by construction.
AUTO = "auto"
BATCH = "batch"
HOLD = "hold"

#: A new file with one of these suffixes can run: held, always.
SCRIPT_SUFFIXES = frozenset({
    ".js", ".mjs", ".cjs", ".sh", ".py", ".rb", ".pl", ".php",
    ".ps1", ".bat", ".cmd", ".exe", ".dll", ".so", ".bin",
})

#: Changes limited to these suffixes are prose or pictures: batchable.
PROSE_SUFFIXES = frozenset({
    ".md", ".mdx", ".txt", ".rst",
    ".png", ".svg", ".jpg", ".jpeg", ".gif", ".webp",
})

#: Hook and plugin wiring is never boring: held, always.
HOOK_NAMES = frozenset({"hooks.json", "plugin.json", "settings.json", "hooks.yaml"})

#: The only tree mode a vendored skill file may have. Everything else is
#: held: 100755 can run, a symlink (120000) points at bytes nobody vendored,
#: a gitlink (160000) is a commit nobody vendored.
APPROVED_MODE = "100644"
SYMLINK_MODE = "120000"
GITLINK_MODE = "160000"

#: A batchable diff stays small enough to glance at in one go.
BATCH_MAX_FILES = 20
BATCH_MAX_LINES = 300


def _normalized_scope(scope: str) -> str:
    """Git's own view of a manifest scope.

    Manifest scopes arrive with Windows backslashes (`skills\\demo`), a
    leading `./`, a trailing slash or stray spaces, and git matches none of
    those forms against the paths it prints.
    """
    cleaned = scope.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.rstrip("/")


def _scope_pathspec(scope: str) -> list[str]:
    """`-- <scope>` as a literal path.

    Git's pathspecs are patterns: a scope whose name contains `*` or `[`
    would be read as a glob by `diff` and `ls-tree` while the prefix check
    reads it literally, and `:(literal)` makes the three readings the same
    by construction.
    """
    return [] if scope in (".", "") else ["--", f":(literal){scope}"]


def _in_scope(path: str, scope: str) -> bool:
    scope = _normalized_scope(scope)
    return scope in (".", "") or path == scope or path.startswith(scope + "/")


def _empty_scope_verdict(entries: list[tuple[str, str]], scope: str) -> tuple[str, str, str]:
    """The verdict when nothing in the diff falls inside the scope.

    No entries at all: the vendored bytes really are identical (AUTO).
    Entries the scope cannot place: the comparison is broken, and AUTO there
    would wave a third-party change through unread (HOLD).
    """
    if entries:
        return (
            HOLD,
            f"the diff lists {len(entries)} file(s), none inside scope {scope!r}",
            t("The folder check does not add up: I leave it and ask you to look."),
        )
    return (
        AUTO,
        "vendored bytes identical between pin and HEAD",
        t("The content is the same as before: only the number changes."),
    )


def _added_file_violation(name: str) -> tuple[str, str] | None:
    """The (reason, plain) that holds one added file, or None when boring.

    A new file is held when it can run or when it wires a hook; the shape of
    the bytes is the scope's business, checked on every scoped path.
    """
    if Path(name).suffix.lower() in SCRIPT_SUFFIXES:
        return f"new script added: {name}", t("There is a new program inside ({name}): look at it first.", name=name)
    if Path(name).name in HOOK_NAMES or "/hooks/" in name:
        return (f"new hook wiring added: {name}",
                t("It touches the automatic hooks ({names}): look at it first.", names=name))
    return None


def _parse_name_status_z(output: str) -> list[tuple[str, str]]:
    """Parses `git diff --name-status -z`: STATUS NUL PATH NUL records.

    Renames carry an extra path (the new one wins). Anything unreadable
    yields no entries, which the caller reads as HOLD, never AUTO.
    """
    tokens = output.split("\0")
    entries: list[tuple[str, str]] = []
    i = 0
    while i < len(tokens):
        flag = tokens[i]
        i += 1
        if not flag or i >= len(tokens):
            break
        name = tokens[i]
        i += 1
        if flag.startswith("R") and i < len(tokens):
            name = tokens[i]
            i += 1
        if name:
            entries.append((flag, name))
    return entries
