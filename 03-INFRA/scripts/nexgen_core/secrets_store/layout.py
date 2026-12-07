"""Where the store's files live: the encrypted store in the Vault, the machine key and the runtime file outside it."""
from __future__ import annotations

import os
import platform
from dataclasses import dataclass
from pathlib import Path

from nexgen_core import deposit_env
from nexgen_core.paths import resolve_home, resolve_vault_data

STORE_NAME = "secrets.yaml.age"


@dataclass(frozen=True)
class Layout:
    """Every path the store touches, resolved once so a test points them all at a temporary folder."""

    secrets_dir: Path  # <vault>/99-SECRETS
    key_dir: Path  # this machine's key, outside the Vault
    env_file: Path  # the file the CLIs and servers read
    host: str

    @property
    def store(self) -> Path:
        return self.secrets_dir / STORE_NAME

    @property
    def recipients_dir(self) -> Path:
        return self.secrets_dir / "recipients"

    @property
    def identity(self) -> Path:
        return self.key_dir / "identity.agekey"

    @property
    def public_key(self) -> Path:
        return self.key_dir / "identity.agepub"


def host_name() -> str:
    return os.environ.get("NEXGEN_SECRETS_HOST") or platform.node() or "host"


def current() -> Layout:
    """The layout of this machine, from the environment the engine already honors."""
    key_dir = os.environ.get("NEXGEN_SECRETS_KEY_DIR")
    return Layout(
        secrets_dir=resolve_vault_data() / "99-SECRETS",
        key_dir=Path(key_dir) if key_dir else resolve_home() / ".config" / "nexgen" / "secrets",
        env_file=deposit_env.deposit_path(),
        host=host_name(),
    )
