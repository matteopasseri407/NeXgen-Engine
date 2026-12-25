"""DeepSeek Harness adapter: the product's installed footprint, and its save reminders.

DSH is the sixth runtime for the connectors and for privacy. Its guardrail
surface (a Cordis plugin) is not verified on a running build, so this adapter
does not invent a registration: the base contract explicitly allows `None`,
which means "no verified guardrail hookup". What it does answer is the one
question the MCP renderer must not guess: is the harness actually on this
machine? The save reminders go in through the optional hook bridge, see
`runtimes/dsh_hooks.py`. The patch file this layer writes is never a valid signal, because the
engine creates it; the launcher and the app's own first-run id are.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from nexgen_core.paths import DSH_WINDOWS_LAUNCHER, dsh_home
from nexgen_core.runtimes.base import GuardrailError, Runtime
from nexgen_core.save_reminders import BRIEFING_NAME, CHECKPOINT_NAME, REMINDER_SOURCES, ReminderSettings


def _installer_launcher() -> Path | None:
    """The launcher the Windows installer leaves behind, which is not on PATH."""
    if os.name != "nt":
        return None
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if not local_app_data:
        return None
    candidate = Path(local_app_data) / DSH_WINDOWS_LAUNCHER
    return candidate if candidate.is_file() else None


class DshRuntime(Runtime):
    """The DeepSeek Harness adapter."""

    name = "dsh"

    def is_installed(self, home: Path) -> bool:
        """Whether the harness itself left a footprint in this home or on this PATH.

        Two signals, both the product's own: `~/.dsh/.anonymous-user-id`, written
        by the app the first time it starts, and a launcher (`dsh` on the PATH for
        an npm install, or the installer's own copy on Windows). The patch file is
        deliberately absent from this list: the MCP renderer writes it on every
        cycle, so it says nothing about whether DSH exists.
        """
        if (dsh_home(home) / ".anonymous-user-id").is_file():
            return True
        return bool(shutil.which("dsh")) or _installer_launcher() is not None

    def install_guardrail(
        self, home: Path, hook_source: Path, engine_hooks_dir: Path
    ) -> str | None:
        """No verified hookup yet: a registration nobody can prove would be worse than none."""
        del home, hook_source, engine_hooks_dir
        return None

    def install_save_reminders(self, home: Path, engine_hooks_dir: Path, settings: ReminderSettings) -> str | None:
        """Links the briefing and the end-of-session reminder into each profile that has the hook bridge.

        Switched off, or with no profile carrying the bridge, the rows and the files are taken back; a
        machine that never had either gets nothing written.
        """
        from nexgen_core.mcp_render.dsh_profiles import served_patches
        from nexgen_core.runtimes import dsh_hooks

        patches = served_patches(home)
        linkable = {name for name, patch in patches if settings.deployed and dsh_hooks.bridge_installed(patch)}
        directory = dsh_hooks.hooks_dir(home)
        files_changed = self._sync_hook_files(directory, home, engine_hooks_dir, settings, bool(linkable))
        changed = [
            name for name, patch in patches if self._relink(patch, directory, name in linkable)
        ]
        if changed:
            return f"dsh: save reminders {'linked' if linkable else 'removed'} in profiles {', '.join(changed)}"
        if files_changed:
            return f"dsh: save reminders {'updated' if linkable else 'removed'} in {directory}"
        return None

    def _sync_hook_files(
        self, directory: Path, home: Path, engine_hooks_dir: Path, settings: ReminderSettings, wanted: bool,
    ) -> bool:
        """The scripts, their sidecar and the bridge's hook file, present only while a profile uses them."""
        from nexgen_core.runtimes.dsh_hooks import HOOKS_FILE, hooks_text

        sources = (*REMINDER_SOURCES, CHECKPOINT_NAME, BRIEFING_NAME)
        effective = settings if wanted else ReminderSettings(enabled=False, cleanup=False)
        changed = self.sync_reminder_files(directory, home, engine_hooks_dir, effective, sources)
        hooks = directory / HOOKS_FILE
        if not wanted:
            return self.remove_deployed(hooks) or changed
        return self.deploy_bytes(hooks, hooks_text(directory).encode("utf-8")) or changed

    def _relink(self, patch: Path, directory: Path, link: bool) -> bool:
        import yaml  # not at the top: the installer's --check loads this registry before the libraries exist

        from nexgen_core.runtimes.dsh_hooks import relinked_text

        try:
            text = relinked_text(patch, directory, link)
        except (ValueError, yaml.YAMLError) as exc:
            raise GuardrailError(f"{self.name}: {patch} is not a readable patch list ({exc})") from exc
        if text is None:
            return False
        self.backup(patch)
        self.atomic_write(patch, text)
        return True

    def reminder_dir(self, home: Path) -> Path:
        from nexgen_core.runtimes.dsh_hooks import hooks_dir

        return hooks_dir(home)

    def save_reminder_events(self, home: Path) -> tuple[str, ...]:
        import yaml

        from nexgen_core.runtimes.dsh_hooks import linked_events

        try:
            return linked_events(home)
        except (OSError, ValueError, yaml.YAMLError):  # nexgen: allow reason="an unreadable patch carries no reminders; the MCP drift check reports the file itself"
            return ()
