"""Memory spaces: several note servers, each given to some computers.

`reader` is the one reader of `spaces.yaml` (server and computer side use it), `model` the access rule, `node`
what the registry means on this computer, `edit` and `changes` the line-by-line writes of the commands.
"""
from nexgen_core.spaces.model import ALL, COMMON, READ, WRITE, Registry, Role, Space, env_names
from nexgen_core.spaces.reader import FILE_NAME, Problem, SpacesError, load, parse

__all__ = ["ALL", "COMMON", "FILE_NAME", "READ", "WRITE", "Problem", "Registry", "Role", "Space", "SpacesError",
           "env_names", "load", "parse"]
