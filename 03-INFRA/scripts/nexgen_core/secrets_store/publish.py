"""Publishes the encrypted store after a command changed it, so the Vault is not left with unsaved work.

One job: send the store and this machine's recipient file, by name, the way `nexgen vault push <file>` does.
Only those two paths, both unreadable or public, and a message that names no key and holds no value.
"""
from __future__ import annotations

from nexgen_core.errors import NexgenError
from nexgen_core.git_ops_state import pending_changes
from nexgen_core.i18n import t
from nexgen_core.publisher import Publisher
from nexgen_core.secrets_store.layout import Layout

MESSAGE = "update: encrypted secrets store"


def publish(layout: Layout) -> tuple[bool, str]:
    """(done, one line to show when not). Done also when the Vault is no git checkout or nothing changed."""
    root = layout.secrets_dir.parent
    if not (root / ".git").exists():
        return True, ""
    wanted = [layout.store, layout.recipients_dir / f"{layout.host}.pub"]
    files = sorted(pending_changes(root, [path.relative_to(root).as_posix() for path in wanted if path.exists()]))
    if not files:
        return True, ""
    try:
        code, said = Publisher(root).publish(message=MESSAGE, files=files)
    except NexgenError as exc:
        code, said = 1, str(exc)
    if code == 0:
        return True, ""
    lines = said.strip().splitlines()
    return False, t("The key is saved but not published ({why}): run nexgen vault push {files}",
                    why=lines[0] if lines else code, files=" ".join(files))
