"""Safe Git operations and remote management for NeXgen Engine v2.

Non-negotiable safety rules:
1. A working tree with unsaved user changes (dirty) is NEVER touched.
2. If there's a conflict or a rebase in progress, the operation stops immediately and states the abort command.
3. The authoritative push uses fetch + divergence check, with a clean rebase before publishing.
4. Configured mirrors are updated after the primary remote; a mirror failure never invalidates the primary.

The behaviour lives in `git_ops_run` (the git call), `git_ops_remote` (remote and ref safety),
`git_ops_state` (state inspection), `git_ops_quarantine` and `git_ops_publish`; this module
re-exports their public names so every importer keeps using `git_ops`.
"""
from __future__ import annotations

from nexgen_core.git_ops_publish import (  # noqa: F401 - re-exported: importers keep using git_ops
    fast_forward_merge,
    publish_changes,
)
from nexgen_core.git_ops_quarantine import (  # noqa: F401 - re-exported: importers keep using git_ops
    list_quarantine_branches,
    quarantine_diverged_commits,
)
from nexgen_core.git_ops_remote import (  # noqa: F401 - re-exported: importers keep using git_ops
    ENGINE_UPSTREAMS,
    assert_safe_git_refs,
    engine_upstream_remotes,
    normalize_remote_url,
    resolve_remotes,
)
from nexgen_core.git_ops_run import run_git  # noqa: F401 - re-exported: importers keep using git_ops
from nexgen_core.git_ops_state import (  # noqa: F401 - re-exported: importers keep using git_ops
    INFRA_PATH_PREFIXES,
    GitState,
    GitStatusResult,
    auto_commit_infra_files,
    check_conflicts_or_rebase,
    get_current_branch,
    get_uncommitted_files,
    get_untracked_infra_files,
    inspect_git_state,
    is_infra_file,
    oldest_unpublished_commit_timestamp,
)
