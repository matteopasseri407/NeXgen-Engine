"""One token per computer for one space: where the space keeps them and who may have one.

One job: turn "this computer, this space" into an entry of that space's clients file, with one of two modes,
read or read-write.
Why it exists: a space instance has its own clients file, and its registry says which computers may reach
it. `nexgen deploy vault-mcp` writes that answer beside the instance (`space.json`), so the command a person
types on the server cannot hand a token to a computer the registry leaves out.

The server keeps fingerprints only; the token is returned once, to the caller that asked for it.
"""
from __future__ import annotations

import json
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
    nodes: tuple[str, ...] | None  # None: every computer
    read_only_nodes: tuple[str, ...]

    def mode_for(self, computer: str, read_only: bool) -> str:
        """The mode this computer's token gets, or a refusal when the space leaves it out."""
        if computer in self.read_only_nodes:
            return READ
        if self.nodes is not None and computer not in self.nodes:
            raise ClientsFileError(
                f"computer {computer!r} is not listed for space {self.space!r}: add it to the space's 'nodes' "
                "(or 'read_only_nodes') in spaces.yaml and run 'nexgen deploy vault-mcp' again"
            )
        return READ if read_only else READ_WRITE


def load_space(space: str, spaces_dir: Path = DEFAULT_SPACES_DIR) -> SpaceAccess:
    """The deployed space's own file; an instance nobody deployed has no tokens to manage."""
    path = Path(spaces_dir) / space / INSTANCE_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        nodes = data["nodes"]
        return SpaceAccess(
            space=space,
            clients_file=Path(data["clients_file"]),
            token_variable=data["token_variable"],
            nodes=None if nodes == "all" else tuple(nodes),
            read_only_nodes=tuple(data["read_only_nodes"]),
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
