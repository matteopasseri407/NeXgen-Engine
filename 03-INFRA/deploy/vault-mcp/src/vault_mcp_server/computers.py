"""One token per computer for one space: where the space keeps them and who may have one.

One job: turn "this computer, this space" into an entry of that space's clients file, with one of two modes,
read or read-write.
Why it exists: a space instance has its own clients file, and the registry says which computers may reach
it. `nexgen deploy vault-mcp` writes beside the instance (`space.json`) where that registry is, and this
command asks it through the engine's one reader (`nexgen_core.spaces`), roles included. So the command a
person types on the server cannot hand a token to a computer the registry leaves out.

The server keeps fingerprints only; the token is returned once, to the caller that asked for it.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

from .clients import ALL_SPACES, ClientsFileError

#: Where `nexgen deploy vault-mcp` keeps the instances: `03-INFRA/deploy/spaces/<space>/`.
DEFAULT_SPACES_DIR = Path(__file__).resolve().parents[3] / "spaces"
INSTANCE_FILE = "space.json"
READ = "read"
READ_WRITE = "read-write"


@dataclass(frozen=True)
class SpaceAccess:
    """What one deployed space says about its tokens."""

    space: str
    clients_file: Path
    token_variable: str
    registry: Path

    def mode_for(self, computer: str, read_only: bool) -> str:
        """The mode this computer's token gets, or a refusal when the registry leaves it out."""
        access = _registry_access(self.registry, self.space, computer)
        if access is None:
            raise ClientsFileError(
                f"computer {computer!r} is not given space {self.space!r}: grant it with "
                f"'nexgen space grant {self.space} {computer}' (or through its role) and bring the registry here"
            )
        return READ if read_only or access == READ else READ_WRITE


def _registry_access(path: Path, space: str, computer: str) -> str | None:
    """`read`, `write` or None, as the engine's registry reader answers. Runs on the host, never in the image."""
    scripts = str(DEFAULT_SPACES_DIR.parents[1] / "scripts")
    if scripts not in sys.path:
        sys.path.append(scripts)
    try:
        from nexgen_core import spaces
    except ImportError as exc:
        raise ClientsFileError(f"the engine cannot be loaded from {scripts} ({exc}): use the Python that runs nexgen") from exc
    try:
        registry = spaces.load(path)
    except spaces.SpacesError as exc:
        raise ClientsFileError(str(exc)) from exc
    if registry is None or space not in registry.spaces:
        raise ClientsFileError(f"{path} does not declare space {space!r}")
    found = registry.grant(space, computer)
    return found[0] if found else None


def load_space(space: str, spaces_dir: Path = DEFAULT_SPACES_DIR) -> SpaceAccess:
    """The deployed space's own file; an instance nobody deployed has no tokens to manage."""
    path = Path(spaces_dir) / space / INSTANCE_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return SpaceAccess(
            space=space,
            clients_file=Path(data["clients_file"]),
            token_variable=data["token_variable"],
            registry=Path(data["registry"]),
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ClientsFileError(
            f"space {space!r} is not deployed here ({path} cannot be read): run 'nexgen deploy vault-mcp --space {space}'"
        ) from exc


def grant(mode: str) -> tuple[list[str], list[str]]:
    """The `read` and `write` lists of a mode, in the clients file's own terms."""
    return [ALL_SPACES], [ALL_SPACES] if mode == READ_WRITE else []


def mode_of(entry: dict) -> str:
    """The mode a clients file entry amounts to."""
    return READ_WRITE if entry["write"] else READ
